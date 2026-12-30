from pathlib import Path

from app.services.ingestion.chunker import ChunkPayload
from app.services.ingestion.docx import extract_docx
from app.services.ingestion.excel import extract_excel
from app.services.ingestion.image import extract_image
from app.services.ingestion.pdf import extract_pdf
from app.services.ingestion.pptx import extract_pptx
from app.services.ingestion.video import extract_video

SUPPORTED = {
    ".pdf": extract_pdf,
    ".docx": extract_docx,
    ".pptx": extract_pptx,
    ".xlsx": extract_excel,
    ".csv": extract_excel,
    ".png": extract_image,
    ".jpg": extract_image,
    ".jpeg": extract_image,
    ".webp": extract_image,
    ".mp4": extract_video,
    ".mov": extract_video,
    ".mp3": extract_video,
    ".wav": extract_video,
    ".m4a": extract_video,
}


def extract_document(path: str) -> list[ChunkPayload]:
    ext = Path(path).suffix.lower()
    fn = SUPPORTED.get(ext)
    if not fn:
        raise ValueError(f"Unsupported file type: {ext}")
    return fn(path)
