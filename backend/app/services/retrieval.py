from app.services.embeddings import embeddings
from app.services.vector_store import vector_store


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


def search(question: str, document_ids: list[str], limit: int = 6) -> list[dict]:
    vec = embeddings.embed_texts([question])[0]
    return vector_store.search(query_vector=vec, document_ids=document_ids, limit=limit)
