from pptx import Presentation

from app.services.ingestion.chunker import ChunkPayload, chunk_text


def extract_pptx(path: str) -> list[ChunkPayload]:
    prs = Presentation(path)
    chunks: list[ChunkPayload] = []
    idx = 0
    for slide_no, slide in enumerate(prs.slides, start=1):
        texts: list[str] = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text:
                t = shape.text.strip()
                if t:
                    texts.append(t)
        # notes
        try:
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    texts.append("Notes: " + notes)
        except Exception:
            pass
        text = "\n".join(texts)
        for c in chunk_text(text, slide=slide_no, section_title=f"Slide {slide_no}"):
            c.chunk_index = idx
            chunks.append(c)
            idx += 1
    return chunks
