import re
from collections import defaultdict
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Chunk
from app.services.embeddings import embeddings
from app.services.vector_store import vector_store

_reranker = None
_reranker_loaded = False


def build_prompt(question: str, context_chunks: list[dict], history: list[dict] | None = None) -> list[dict]:
    context_blocks = []
    for i, c in enumerate(context_chunks, start=1):
        loc = []
        if c.get("page"):
            loc.append(f"page {c['page']}")
        if c.get("slide"):
            loc.append(f"slide {c['slide']}")
        if c.get("sheet"):
            loc.append(f"sheet {c['sheet']}")
        if c.get("start_ts") is not None:
            loc.append(f"t={c['start_ts']}")
        label = ", ".join(loc) or "source"
        context_blocks.append(f"[{i}] ({label}, doc={c.get('document_id','')})\n{c.get('text','')}")
    context = "\n\n".join(context_blocks) if context_blocks else "No context retrieved."

    system = (
        "You are Sodhnus AI, a document assistant. Answer ONLY using the provided context. "
        "If the answer is not in the context, say you could not find it in the document. "
        "Cite sources using [1], [2] style that map to the provided context blocks. Be concise and accurate."
    )
    messages: list[dict] = [{"role": "system", "content": system}]
    for m in (history or [])[-8:]:
        messages.append({"role": m["role"], "content": m["content"]})
    user = f"Context:\n{context}\n\nQuestion: {question}"
    messages.append({"role": "user", "content": user})
    return messages


def format_citations(chunks: list[dict]) -> list[dict]:
    cites = []
    for i, c in enumerate(chunks, start=1):
        cites.append(
            {
                "id": i,
                "document_id": c.get("document_id"),
                "page": c.get("page"),
                "slide": c.get("slide"),
                "sheet": c.get("sheet"),
                "start_ts": c.get("start_ts"),
                "snippet": (c.get("text") or "")[:200],
                "score": c.get("score"),
            }
        )
    return cites


def _chunk_key(c: dict) -> tuple:
    return (str(c.get("document_id") or ""), int(c.get("chunk_index") or 0))


def _query_terms(question: str) -> list[str]:
    terms = re.findall(r"[A-Za-z0-9_]{3,}", (question or "").lower())
    stop = {"the", "and", "for", "with", "that", "this", "from", "are", "was", "were", "what", "about", "tell", "find", "you", "can", "any", "document"}
    out = []
    seen = set()
    for t in terms:
        if t in stop or t in seen:
            continue
        seen.add(t)
        out.append(t)
    return out[:8]


async def _keyword_search(question: str, document_ids: list[str], db: AsyncSession, limit: int = 20) -> list[dict]:
    if not document_ids:
        return []
    terms = _query_terms(question)
    q = (question or "").strip()
    if not q:
        return []
    doc_uuids = []
    for d in document_ids:
        try:
            doc_uuids.append(UUID(str(d)))
        except Exception:
            pass
    if not doc_uuids:
        return []
    filters = [Chunk.document_id.in_(doc_uuids)]
    score_parts = []
    if terms:
        like_filters = [Chunk.text.ilike(f"%{t}%") for t in terms]
        filters.append(or_(*like_filters))
        for t in terms:
            score_parts.append(func.case((Chunk.text.ilike(f"%{t}%"), 1), else_=0))
    else:
        filters.append(Chunk.text.ilike(f"%{q[:120]}%"))
        score_parts.append(func.case((Chunk.text.ilike(f"%{q[:120]}%"), 1), else_=0))
    score_expr = sum(score_parts) if len(score_parts) > 1 else score_parts[0]
    stmt = (
        select(Chunk, score_expr.label("lex_score"))
        .where(*filters)
        .order_by(score_expr.desc(), Chunk.chunk_index.asc())
        .limit(limit)
    )
    try:
        res = await db.execute(stmt)
    except Exception:
        return []
    rows = res.all()
    out = []
    for chunk, lex_score in rows:
        out.append(
            {
                "document_id": str(chunk.document_id),
                "chunk_index": chunk.chunk_index,
                "text": chunk.text,
                "page": chunk.page,
                "slide": chunk.slide,
                "sheet": chunk.sheet,
                "start_ts": chunk.start_ts,
                "end_ts": chunk.end_ts,
                "section_title": chunk.section_title,
                "score": float(lex_score or 0),
                "lex_score": float(lex_score or 0),
            }
        )
    return out


def _rrf_merge(vector_hits: list[dict], lexical_hits: list[dict], *, k: int = 60) -> list[dict]:
    merged: dict[tuple, dict] = {}
    scores: dict[tuple, float] = defaultdict(float)
    for rank, item in enumerate(vector_hits, start=1):
        key = _chunk_key(item)
        merged.setdefault(key, {**item})
        scores[key] += 1.0 / (k + rank)
        merged[key]["vector_rank"] = rank
        merged[key]["vector_score"] = item.get("score")
    for rank, item in enumerate(lexical_hits, start=1):
        key = _chunk_key(item)
        if key not in merged:
            merged[key] = {**item}
        else:
            merged[key].setdefault("lex_score", item.get("lex_score"))
        scores[key] += 1.0 / (k + rank)
        merged[key]["lex_rank"] = rank
        merged[key]["lex_score"] = item.get("lex_score", merged[key].get("lex_score"))
    out = []
    for key, item in merged.items():
        item["rrf_score"] = scores[key]
        out.append(item)
    out.sort(key=lambda x: x.get("rrf_score", 0.0), reverse=True)
    return out


def _get_reranker():
    global _reranker, _reranker_loaded
    if _reranker_loaded:
        return _reranker
    _reranker_loaded = True
    try:
        from sentence_transformers import CrossEncoder

        _reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    except Exception:
        _reranker = None
    return _reranker


def _lexical_overlap_score(question: str, text: str) -> float:
    terms = _query_terms(question)
    if not terms:
        return 0.0
    hay = (text or "").lower()
    hits = sum(1 for t in terms if t in hay)
    return hits / len(terms)


def _rerank(question: str, candidates: list[dict], limit: int) -> list[dict]:
    if not candidates:
        return []
    reranker = _get_reranker()
    top = candidates[: max(limit * 4, 20)]
    if reranker is not None:
        try:
            pairs = [(question, (c.get("text") or "")[:1200]) for c in top]
            scores = reranker.predict(pairs)
            for c, s in zip(top, scores):
                c["rerank_score"] = float(s)
            top.sort(key=lambda x: (x.get("rerank_score", 0.0), x.get("rrf_score", 0.0)), reverse=True)
            return top[:limit]
        except Exception:
            pass
    for c in top:
        overlap = _lexical_overlap_score(question, c.get("text") or "")
        c["rerank_score"] = overlap + float(c.get("rrf_score", 0.0))
    top.sort(key=lambda x: (x.get("rerank_score", 0.0), x.get("rrf_score", 0.0)), reverse=True)
    return top[:limit]


async def search(question: str, document_ids: list[str], db: AsyncSession, limit: int = 6) -> list[dict]:
    q = (question or "").strip()
    if not q or not document_ids:
        return []

    vector_hits: list[dict] = []
    try:
        vec = embeddings.embed_texts([q])[0]
        vector_hits = vector_store.search(query_vector=vec, document_ids=document_ids, limit=max(limit * 4, 20))
    except Exception:
        vector_hits = []

    lexical_hits = await _keyword_search(q, document_ids, db, limit=max(limit * 4, 20))
    merged = _rrf_merge(vector_hits, lexical_hits)
    if not merged:
        return vector_hits[:limit] or lexical_hits[:limit]
    return _rerank(q, merged, limit)
