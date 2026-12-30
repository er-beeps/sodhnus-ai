from docx import Document as DocxDocument

from app.services.ingestion.chunker import ChunkPayload, chunk_text


def extract_docx(path: str) -> list[ChunkPayload]:
    doc = DocxDocument(path)
    parts: list[tuple[str | None, str]] = []
    current_heading = None
    buf: list[str] = []
    for para in doc.paragraphs:
        style = (para.style.name or "").lower() if para.style else ""
        text = (para.text or "").strip()
        if not text:
            continue
        if style.startswith("heading"):
            if buf:
                parts.append((current_heading, "\n".join(buf)))
                buf = []
            current_heading = text
        else:
            buf.append(text)
    if buf:
        parts.append((current_heading, "\n".join(buf)))

    chunks: list[ChunkPayload] = []
    idx = 0
    for heading, text in parts:
        for c in chunk_text(text, section_title=heading):
            c.chunk_index = idx
            chunks.append(c)
            idx += 1
    return chunks
