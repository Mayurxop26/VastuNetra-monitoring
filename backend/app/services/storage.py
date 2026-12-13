"""File storage abstraction.

All code stores files through `get_storage()`. Keys are relative POSIX paths such as
"12/34/2026-12-13/<uuid>.jpg". A cloud backend (S3, Azure Blob, ...) can be added
later by implementing StorageService and registering it in `get_storage()`.
"""
from abc import ABC, abstractmethod
from pathlib import Path, PurePosixPath

from flask import current_app


class StorageService(ABC):
    @abstractmethod
    def save(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    def read(self, key: str) -> bytes: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...


class LocalStorage(StorageService):
    """Stores files under a root folder on local disk (default: <project>/uploads)."""

    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        rel = PurePosixPath(key)
        if rel.is_absolute() or ".." in rel.parts or not rel.parts:
            raise ValueError(f"Unsafe storage key: {key!r}")
        path = (self.root / Path(*rel.parts)).resolve()
        if self.root not in path.parents:
            raise ValueError(f"Storage key escapes root: {key!r}")
        return path

    def save(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()


def get_storage() -> StorageService:
    backend = current_app.config.get("STORAGE_BACKEND", "local")
    if backend == "local":
        return LocalStorage(current_app.config["UPLOAD_FOLDER"])
    raise RuntimeError(f"Unknown STORAGE_BACKEND '{backend}'.")
