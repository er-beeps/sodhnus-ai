from pathlib import Path

from app.services.ingestion.chunker import ChunkPayload, chunk_text


def extract_image(path: str) -> list[ChunkPayload]:
    # MVP fallback: store filename as context. OCR/vision can be plugged in here.
    name = Path(path).name
    text = f"Image file: {name}. (OCR/vision extraction not configured in this environment.)"
    chunks: list[ChunkPayload] = []
    for c in chunk_text(text, section_title=name):
        c.chunk_index = 0
        chunks.append(c)
    return chunks
