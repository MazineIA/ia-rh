from io import BytesIO
from zipfile import ZipFile

import pytest

from app.config import Settings
from app.documents import build_antivirus, build_storage
from app.services.documents import DOCX_MIME, PDF_MIME, detect_document_mime


def test_detects_pdf_from_content_not_filename() -> None:
    assert detect_document_mime(b"%PDF-1.7\nsynthetic") == PDF_MIME
    assert detect_document_mime(b"not a pdf") is None


def test_detects_docx_from_required_zip_entries() -> None:
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types />")
        archive.writestr("word/document.xml", "<document />")
    assert detect_document_mime(buffer.getvalue()) == DOCX_MIME


def test_fake_document_providers_are_forbidden_in_production() -> None:
    settings = Settings(environment="production")
    with pytest.raises(RuntimeError, match="fake storage"):
        build_storage(settings)
    with pytest.raises(RuntimeError, match="fake antivirus"):
        build_antivirus(settings)
