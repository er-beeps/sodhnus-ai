from pathlib import Path

from app.services.ingestion.chunker import ChunkPayload, chunk_text


def extract_video(path: str) -> list[ChunkPayload]:
    # MVP fallback: register the video as a source. Whisper transcription is plugged in here.
    name = Path(path).name
    text = f"Video file: {name}. (Transcription not configured in this environment.)"
    chunks: list[ChunkPayload] = []
    for c in chunk_text(text, section_title=name, start_ts=0.0, end_ts=None):
        c.chunk_index = 0
        chunks.append(c)
    return chunks
