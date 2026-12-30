import json
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.core.db import get_db
from app.models.entities import Chat, ChatDocument, Document, Message, User
from app.schemas.schemas import AskIn, ChatCreateIn, ChatOut, MessageOut
from app.services.auth import current_user
from app.services.llm import llm
from app.services.retrieval import build_prompt, format_citations, search

router = APIRouter(prefix="/api/chats", tags=["chats"])


async def _get_chat(db: AsyncSession, chat_id: UUID, user_id: UUID) -> Chat:
    res = await db.execute(select(Chat).where(Chat.id == chat_id, Chat.user_id == user_id, Chat.deleted_at.is_(None)))
    chat = res.scalar_one_or_none()
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    return chat


@router.post("", status_code=201, response_model=ChatOut)
async def create_chat(body: ChatCreateIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    if not body.document_ids:
        raise HTTPException(status_code=400, detail="Select at least one document")
    # verify docs belong to user
    res = await db.execute(
        select(Document.id).where(
            Document.user_id == user.id,
            Document.deleted_at.is_(None),
            Document.id.in_(body.document_ids),
        )
    )
    found = {str(r[0]) for r in res.all()}
    missing = [str(d) for d in body.document_ids if str(d) not in found]
    if missing:
        raise HTTPException(status_code=400, detail="Invalid document selection")

    title = body.title or "New chat"
    chat = Chat(user_id=user.id, title=title)
    db.add(chat)
    await db.flush()
    for doc_id in body.document_ids:
        db.add(ChatDocument(chat_id=chat.id, document_id=doc_id))
    await db.commit()
    await db.refresh(chat)
    return ChatOut(id=chat.id, title=chat.title, created_at=chat.created_at, document_ids=list(body.document_ids))


@router.get("", response_model=list[ChatOut])
async def list_chats(user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    res = await db.execute(
        select(Chat).where(Chat.user_id == user.id, Chat.deleted_at.is_(None)).order_by(Chat.created_at.desc())
    )
    chats = list(res.scalars().all())
    out: list[ChatOut] = []
    for c in chats:
        cd = await db.execute(
            select(ChatDocument.document_id)
            .join(Document, Document.id == ChatDocument.document_id)
            .where(ChatDocument.chat_id == c.id, Document.deleted_at.is_(None))
        )
        doc_ids = [row[0] for row in cd.all()]
        out.append(ChatOut(id=c.id, title=c.title, created_at=c.created_at, document_ids=doc_ids))
    return out


@router.get("/{chat_id}/messages", response_model=list[MessageOut])
async def list_messages(chat_id: UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    await _get_chat(db, chat_id, user.id)
    res = await db.execute(
        select(Message)
        .where(Message.chat_id == chat_id, Message.deleted_at.is_(None))
        .order_by(Message.created_at.asc())
    )
    return list(res.scalars().all())


@router.post("/{chat_id}/messages")
async def ask(chat_id: UUID, body: AskIn, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    chat = await _get_chat(db, chat_id, user.id)

    # document ids for this chat
    cd = await db.execute(
        select(ChatDocument.document_id)
        .join(Document, Document.id == ChatDocument.document_id)
        .where(ChatDocument.chat_id == chat.id, Document.deleted_at.is_(None))
    )
    doc_ids = [str(row[0]) for row in cd.all()]
    if not doc_ids:
        raise HTTPException(status_code=400, detail="Chat has no documents")

    # history
    hist_res = await db.execute(
        select(Message)
        .where(Message.chat_id == chat.id, Message.deleted_at.is_(None))
        .order_by(Message.created_at.asc())
    )
    history = [{"role": m.role, "content": m.content} for m in hist_res.scalars().all()]

    # store user message
    user_msg = Message(chat_id=chat.id, role="user", content=body.question)
    db.add(user_msg)
    await db.commit()

    # retrieve context
    chunks = search(body.question, doc_ids, limit=6)
    messages = build_prompt(body.question, chunks, history)

    async def event_stream():
        answer_parts: list[str] = []
        try:
            async for token in llm.stream(messages):
                answer_parts.append(token)
                yield {"event": "token", "data": json.dumps({"text": token})}
            citations = format_citations(chunks)
            yield {"event": "citations", "data": json.dumps(citations)}
            yield {"event": "done", "data": "{}"}

            # persist assistant message
            async with (await _new_session()) as s2:
                msg = Message(
                    chat_id=chat.id,
                    role="assistant",
                    content="".join(answer_parts),
                    citations_json=citations,
                )
                s2.add(msg)
                await s2.commit()
        except Exception as e:
            yield {"event": "error", "data": json.dumps({"message": str(e)})}

    return EventSourceResponse(event_stream())


async def _new_session():
    # local import to avoid circulars; small helper for background-safe write
    from app.core.db import SessionLocal

    return SessionLocal()


@router.delete("/{chat_id}")
async def delete_chat(chat_id: UUID, user: User = Depends(current_user), db: AsyncSession = Depends(get_db)):
    chat = await _get_chat(db, chat_id, user.id)
    now = datetime.now(timezone.utc)
    chat.deleted_at = now
    msgs = await db.execute(select(Message).where(Message.chat_id == chat.id, Message.deleted_at.is_(None)))
    for m in msgs.scalars().all():
        m.deleted_at = now
    await db.commit()
    return {"ok": True}
