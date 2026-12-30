import pandas as pd

from app.services.ingestion.chunker import ChunkPayload, chunk_text


def extract_excel(path: str) -> list[ChunkPayload]:
    xls = pd.ExcelFile(path)
    chunks: list[ChunkPayload] = []
    idx = 0
    for sheet in xls.sheet_names:
        df = pd.read_excel(xls, sheet_name=sheet)
        if df.empty:
            continue
        # Convert rows into readable text blocks with headers repeated.
        headers = [str(c) for c in df.columns]
        rows: list[str] = []
        for _, row in df.iterrows():
            parts = []
            for h, v in zip(headers, row.tolist()):
                if pd.isna(v):
                    continue
                parts.append(f"{h}: {v}")
            if parts:
                rows.append("; ".join(parts))
        text = f"Sheet: {sheet}\n" + "\n".join(rows)
        for c in chunk_text(text, sheet=sheet, section_title=f"Sheet {sheet}"):
            c.chunk_index = idx
            chunks.append(c)
            idx += 1
    return chunks
