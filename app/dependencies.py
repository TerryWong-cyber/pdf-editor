from functools import lru_cache
from pathlib import Path

from app.config import settings
from app.security import principal
from app.service_identity import delegated_user_id
import hashlib
from app.services.font_resolver import FontResolver
from app.services.pdf_service import PdfService
from app.services.storage import FileStorage


@lru_cache(maxsize=128)
def _storage_for_root(root: Path) -> FileStorage:
    return FileStorage(root)


def get_storage() -> FileStorage:
    user = delegated_user_id()
    owner = hashlib.sha256(("tools-platform:user:" + user).encode()).hexdigest() if user else principal.get()
    root = settings.data_dir.resolve()
    if owner is not None:
        root = root / "owners" / owner
    return _storage_for_root(root)


get_storage.cache_clear = _storage_for_root.cache_clear


def get_pdf_service() -> PdfService:
    return PdfService(get_storage(), FontResolver(settings))


def get_editor_service():
    from app.services.editor_service import EditorService

    return EditorService(get_storage(), get_pdf_service())
