import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from app.core.config import settings


class LocalStorage:
    def __init__(self, base_path: str):
        self.base = Path(base_path)
        self.base.mkdir(parents=True, exist_ok=True)

    async def save(self, file: UploadFile, user_id: str) -> str:
        suffix = Path(file.filename or "upload").suffix
        rel = Path(user_id) / f"{uuid4().hex}{suffix}"
        dest = self.base / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                out.write(chunk)
        await file.seek(0)
        return str(rel).replace("\\", "/")

    def absolute_path(self, rel_path: str) -> Path:
        return self.base / rel_path

    def delete(self, rel_path: str) -> None:
        p = self.absolute_path(rel_path)
        if p.exists():
            p.unlink()

    def open_binary(self, rel_path: str):
        return self.absolute_path(rel_path).open("rb")


storage = LocalStorage(settings.storage_path)
