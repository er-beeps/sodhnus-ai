from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.models.entities import Chunk, Document, User
from app.schemas.schemas import DocumentOut
from app.services.auth import current_user
from app.services.storage import storage
from app.workers.tasks import enqueue_ingest

router = APIRouter(prefix="/api/documents", tags=["documents"])

ALLOWED_EXT = {".pdf", ".docx", ".pptx", ".xlsx", ".csv", ".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".mp3", ".wav", ".m4a"}
MAX_SIZE = 500 * 1024 * 1024  # 500MB (videos)


def validate_file(file: UploadFile) -> None:
    name = (file.filename or "").lower()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if ext not in ALLOWED_EXT:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext or 'unknown'}")


@router.post("", status_code=202, response_model=DocumentOut)
async def upload_document(
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: AsyncSession = Depends(get_db),
):
    validate_file(file)
    # size check (best-effort; UploadFile may be spooled)
    file.file.seek(0, 2)
    size = file.file.tell()
    file.file.seek(0)
    if size > MAX_SIZE:
        raise HTTPException(status_code=400, detail="File too large")

    path = await storage.save(file, str(user.id))
    doc = Document(
        user_id=user.id,
        filename=file.filename or "upload",
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=size,
        storage_path=path,
        status="queued",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    enqueue_ingest(str(doc.id))
    return doc


@router.get("", response_model=list[DocumentOut])
async def list_documents(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Document)
        .where(Document.user_id == user.id, Document.deleted_at.is_(None))
        .order_by(Document.created_at.desc())
    )
    return list(res.scalars().all())


@router.get("/{doc_id}", response_model=DocumentOut)
async def get_document(doc_id: UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Document).where(Document.id == doc_id, Document.user_id == user.id, Document.deleted_at.is_(None))
    )
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/{doc_id}/file")
async def get_document_file(doc_id: UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Document).where(Document.id == doc_id, Document.user_id == user.id, Document.deleted_at.is_(None))
    )
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    path = storage.absolute_path(doc.storage_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing")
    return FileResponse(path, filename=doc.filename, media_type=doc.mime_type)


@router.post("/{doc_id}/retry", status_code=202, response_model=DocumentOut)
async def retry_document(doc_id: UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    from app.services.vector_store import vector_store

    res = await db.execute(
        select(Document).where(Document.id == doc_id, Document.user_id == user.id, Document.deleted_at.is_(None))
    )
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.status not in {"failed", "queued", "parsing", "chunking", "embedding"}:
        raise HTTPException(status_code=409, detail=f"Document cannot be retried from status: {doc.status}")

    vector_store.delete_by_document(str(doc.id))
    await db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
    doc.status = "queued"
    doc.error = None
    doc.page_count = None
    await db.commit()
    await db.refresh(doc)
    enqueue_ingest(str(doc.id))
    return doc


@router.delete("/{doc_id}")
async def delete_document(doc_id: UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    from app.services.vector_store import vector_store

    res = await db.execute(
        select(Document).where(Document.id == doc_id, Document.user_id == user.id, Document.deleted_at.is_(None))
    )
    doc = res.scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    storage.delete(doc.storage_path)
    vector_store.delete_by_document(str(doc.id))
    doc.deleted_at = datetime.now(timezone.utc)
    doc.status = "deleted"
    await db.commit()
    return {"ok": True}
