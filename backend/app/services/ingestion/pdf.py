import fitz  # PyMuPDF

from app.services.ingestion.chunker import ChunkPayload, chunk_text


def extract_pdf(path: str) -> list[ChunkPayload]:
    doc = fitz.open(path)
    chunks: list[ChunkPayload] = []
    idx = 0
    for i, page in enumerate(doc, start=1):
        text = page.get_text("text") or ""
        for c in chunk_text(text, page=i):
            c.chunk_index = idx
            chunks.append(c)
            idx += 1
    doc.close()
    return chunks
