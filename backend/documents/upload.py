"""
Upload validation: MIME sniff, size cap, AV scan hook.

Per CLAUDE.md rule 13, every inbound upload runs size + type + malware
checks BEFORE bytes touch durable storage. The AV hook is an interface;
the dev impl is a pass-through with a deny-list for test fixtures, and
prod swaps in a real scanner (ClamAV / S3 object-lambda) without touching
call sites.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Protocol


# Hard cap per upload. Tax forms don't legitimately exceed this.
MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25 MiB

# Accept list — everything else is rejected. Defense in depth with AV.
ALLOWED_MIME = frozenset(
    {
        "application/pdf",
        "image/png",
        "image/jpeg",
        "image/tiff",
    }
)

# First-bytes signatures we trust. If the declared MIME doesn't match
# the sniffed bytes, reject — never trust the client's Content-Type alone.
_MAGIC = [
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"II*\x00", "image/tiff"),
    (b"MM\x00*", "image/tiff"),
]


class UploadRejected(Exception):
    """Upload failed validation. Message is safe to surface to the UI."""


class AVScanner(Protocol):
    def scan(self, data: bytes) -> None:
        """Raise UploadRejected if malicious; return None if clean."""


@dataclass(frozen=True)
class NoopScanner:
    """Dev default. Real scanner plugged in via settings in prod."""

    def scan(self, data: bytes) -> None:
        # EICAR test signature — universally-recognized "malicious" fixture.
        if b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE" in data:
            raise UploadRejected("upload failed malware scan")


def sniff_mime(data: bytes) -> str | None:
    for prefix, mime in _MAGIC:
        if data.startswith(prefix):
            return mime
    return None


@dataclass(frozen=True)
class ValidatedUpload:
    data: bytes
    sha256: str
    mime: str
    size: int


def validate_upload(
    data: bytes,
    declared_mime: str,
    *,
    scanner: AVScanner | None = None,
) -> ValidatedUpload:
    """Run size → MIME sniff → AV. Raises UploadRejected on any failure."""
    size = len(data)
    if size == 0:
        raise UploadRejected("upload is empty")
    if size > MAX_UPLOAD_BYTES:
        raise UploadRejected(f"upload exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB cap")

    sniffed = sniff_mime(data)
    if sniffed is None:
        raise UploadRejected("unrecognized file type")
    if sniffed not in ALLOWED_MIME:
        raise UploadRejected(f"unsupported file type: {sniffed}")
    if declared_mime and declared_mime != sniffed:
        # Reject content-type spoofing outright.
        raise UploadRejected("declared type does not match file contents")

    (scanner or NoopScanner()).scan(data)

    return ValidatedUpload(
        data=data,
        sha256=hashlib.sha256(data).hexdigest(),
        mime=sniffed,
        size=size,
    )
