"""Upload validator: size cap, MIME sniff, AV hook. No DB touched."""
from __future__ import annotations

import pytest

from documents.upload import MAX_UPLOAD_BYTES, UploadRejected, validate_upload


PDF = b"%PDF-1.7\n%...synthetic W-2 body...\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_rejects_empty():
    with pytest.raises(UploadRejected, match="empty"):
        validate_upload(b"", "application/pdf")


def test_rejects_oversize():
    big = b"%PDF-" + b"A" * MAX_UPLOAD_BYTES
    with pytest.raises(UploadRejected, match="exceeds"):
        validate_upload(big, "application/pdf")


def test_rejects_unknown_magic():
    with pytest.raises(UploadRejected, match="unrecognized"):
        validate_upload(b"not a real pdf", "application/pdf")


def test_rejects_mime_spoof():
    # Declared PDF, but bytes are PNG → must reject.
    with pytest.raises(UploadRejected, match="does not match"):
        validate_upload(PNG, "application/pdf")


def test_accepts_pdf():
    v = validate_upload(PDF, "application/pdf")
    assert v.mime == "application/pdf"
    assert v.size == len(PDF)
    assert len(v.sha256) == 64


def test_av_hook_rejects_eicar():
    # EICAR signature — standard "malicious" test fixture.
    eicar = b"%PDF-" + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE" + b"\n"
    with pytest.raises(UploadRejected, match="malware"):
        validate_upload(eicar, "application/pdf")
