from dataclasses import dataclass


@dataclass
class ChunkPayload:
    text: str
    chunk_index: int
    page: int | None = None
    slide: int | None = None
    sheet: str | None = None
    start_ts: float | None = None
    end_ts: float | None = None
    section_title: str | None = None


def _is_useful_chunk(text: str) -> bool:
    if len(text) < 40:
        return False
    alpha = sum(ch.isalpha() for ch in text)
    return alpha >= 20 and (alpha / max(len(text), 1)) >= 0.2


def chunk_text(text: str, *, max_chars: int = 2200, overlap: int = 250, **meta) -> list[ChunkPayload]:
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    chunks: list[ChunkPayload] = []
    start = 0
    idx = 0
    while start < len(cleaned):
        end = min(len(cleaned), start + max_chars)
        # try to break on sentence boundary
        if end < len(cleaned):
            pivot = cleaned.rfind(". ", start + int(max_chars * 0.6), end)
            if pivot != -1:
                end = pivot + 1
        piece = cleaned[start:end].strip()
        if _is_useful_chunk(piece):
            chunks.append(ChunkPayload(text=piece, chunk_index=idx, **meta))
            idx += 1
        if end >= len(cleaned):
            break
        start = max(end - overlap, start + 1)
    return chunks
