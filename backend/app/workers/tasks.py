import asyncio
import os

from celery import Celery
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.core.config import settings
from app.core.db import SessionLocal
from app.models.entities import Chunk, Document
from app.services.embeddings import embeddings
from app.services.ingestion import extract_document
from app.services.storage import storage
from app.services.vector_store import vector_store

celery_app = Celery("sodhnus", broker=settings.redis_url, backend=settings.redis_url)


def _run(coro):
    return asyncio.run(coro)


@celery_app.task(name="ingest_document")
def ingest_document(document_id: str) -> None:
    _run(_ingest_document_async(document_id))


async def _ingest_document_async(document_id: str) -> None:
    
    engine = create_async_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        )

    SessionFactory = async_sessionmaker(
        engine,
        expire_on_commit=False,
    )
    try:
        async with SessionFactory() as db:
            res = await db.execute(select(Document).where(Document.id == document_id))
            doc = res.scalar_one_or_none()
            if not doc or doc.deleted_at is not None:
                return
            try:
                doc.status = "parsing"
                await db.commit()

                abs_path = str(storage.absolute_path(doc.storage_path))
                chunks = extract_document(abs_path)

                doc.status = "chunking"
                await db.commit()

                # persist chunk rows
                db_chunks: list[Chunk] = []
                for c in chunks:
                    db_chunks.append(
                        Chunk(
                            document_id=doc.id,
                            chunk_index=c.chunk_index,
                            text=c.text,
                            page=c.page,
                            slide=c.slide,
                            sheet=c.sheet,
                            start_ts=c.start_ts,
                            end_ts=c.end_ts,
                            section_title=c.section_title,
                        )
                    )
                db.add_all(db_chunks)
                doc.status = "embedding"
                await db.commit()

                # embed and upsert to vector store
                texts = [c.text for c in chunks]
                vectors = embeddings.embed_texts(texts)
                payloads = []
                for c in chunks:
                    payloads.append(
                        {
                            "document_id": str(doc.id),
                            "user_id": str(doc.user_id),
                            "chunk_index": c.chunk_index,
                            "text": c.text,
                            "page": c.page,
                            "slide": c.slide,
                            "sheet": c.sheet,
                            "start_ts": c.start_ts,
                            "end_ts": c.end_ts,
                            "section_title": c.section_title,
                        }
                    )
                if vectors:
                    vector_store.upsert_chunks(vectors=vectors, payloads=payloads)

                doc.status = "ready"
                doc.error = None
                # rough page/slide count
                if chunks:
                    pages = [c.page for c in chunks if c.page]
                    slides = [c.slide for c in chunks if c.slide]
                    doc.page_count = max(pages) if pages else (max(slides) if slides else None)
                await db.commit()
            except Exception as e:
                doc.status = "failed"
                doc.error = str(e)[:2000]
                await db.commit()
    finally:
        await engine.dispose()

def enqueue_ingest(document_id: str) -> None:
    # In dev without a running worker/Redis, fall back to inline background thread.
    mode = os.getenv("INGEST_MODE", "celery").lower()
    if mode == "inline":
        ingest_document.run(document_id)
        return
    try:
        ingest_document.delay(document_id)
    except Exception:
        # fallback so the app still works in simple local setups
        try:
            import threading

            threading.Thread(target=ingest_document.run, args=(document_id,), daemon=True).start()
        except Exception:
            # last resort: synchronous (blocks request, but better than losing job)
            ingest_document.run(document_id)
