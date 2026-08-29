from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from app.config import Settings


@dataclass(frozen=True)
class SignedUpload:
    url: str
    expires_in_seconds: int


class ObjectStorage(Protocol):
    async def create_upload(self, object_key: str, content_type: str) -> SignedUpload: ...

    async def read(self, object_key: str) -> bytes: ...


class AntivirusScanner(Protocol):
    async def is_clean(self, content: bytes) -> bool: ...


class FakeObjectStorage:
    """In-memory storage used only by development and synthetic tests."""

    def __init__(self) -> None:
        self._objects: dict[str, bytes] = {}

    async def create_upload(self, object_key: str, content_type: str) -> SignedUpload:
        del content_type
        return SignedUpload(url=f"memory://upload/{object_key}", expires_in_seconds=900)

    async def read(self, object_key: str) -> bytes:
        try:
            return self._objects[object_key]
        except KeyError as error:
            raise FileNotFoundError(object_key) from error

    def put_for_test(self, object_key: str, content: bytes) -> None:
        self._objects[object_key] = content


class FakeAntivirusScanner:
    async def is_clean(self, content: bytes) -> bool:
        del content
        return True


class UnconfiguredObjectStorage:
    async def create_upload(self, object_key: str, content_type: str) -> SignedUpload:
        del object_key, content_type
        raise RuntimeError("Object storage is not configured")

    async def read(self, object_key: str) -> bytes:
        del object_key
        raise RuntimeError("Object storage is not configured")


class UnconfiguredAntivirusScanner:
    async def is_clean(self, content: bytes) -> bool:
        del content
        raise RuntimeError("Antivirus is not configured")


@lru_cache
def fake_storage() -> FakeObjectStorage:
    return FakeObjectStorage()


def build_storage(settings: Settings) -> ObjectStorage:
    if settings.storage_provider == "fake":
        if settings.environment not in {"development", "test"}:
            raise RuntimeError(
                "The fake storage provider is forbidden outside development and test"
            )
        return fake_storage()
    return UnconfiguredObjectStorage()


def build_antivirus(settings: Settings) -> AntivirusScanner:
    if settings.antivirus_provider == "fake":
        if settings.environment not in {"development", "test"}:
            raise RuntimeError(
                "The fake antivirus provider is forbidden outside development and test"
            )
        return FakeAntivirusScanner()
    return UnconfiguredAntivirusScanner()
