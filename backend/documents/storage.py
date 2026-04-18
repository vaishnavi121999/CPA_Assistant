"""
MinIO (S3-compatible) document blob storage.

Bytes are AES-GCM envelope-encrypted via core.encryption BEFORE upload
so a MinIO compromise yields no plaintext. The object key is opaque
(`firm/{firm_id}/doc/{uuid}.bin`) and contains no PII. Server-side
encryption is additionally enabled at the bucket level per CLAUDE.md
rule 4 (defense in depth).
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

import boto3
from botocore.client import Config
from django.conf import settings

from core.encryption import decrypt, encrypt


class BlobStore(Protocol):
    def put(self, key: str, data: bytes, *, aad: bytes) -> None: ...
    def get(self, key: str, *, aad: bytes) -> bytes: ...


@dataclass(frozen=True)
class MinIOStore:
    """Upload returns ciphertext key; download decrypts inside trust boundary."""

    bucket: str
    endpoint: str
    access_key: str
    secret_key: str
    region: str

    def _client(self):
        return boto3.client(
            "s3",
            endpoint_url=self.endpoint,
            aws_access_key_id=self.access_key,
            aws_secret_access_key=self.secret_key,
            region_name=self.region,
            config=Config(signature_version="s3v4"),
        )

    def put(self, key: str, data: bytes, *, aad: bytes) -> None:
        # AAD binds ciphertext to the key path — swapping objects breaks auth.
        blob = encrypt(data, aad=aad)
        self._client().put_object(
            Bucket=self.bucket,
            Key=key,
            Body=blob,
        )

    def get(self, key: str, *, aad: bytes) -> bytes:
        resp = self._client().get_object(Bucket=self.bucket, Key=key)
        return decrypt(resp["Body"].read(), aad=aad)


@lru_cache(maxsize=1)
def default_store() -> MinIOStore:
    return MinIOStore(
        bucket=settings.MINIO_BUCKET,
        endpoint=settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        region=settings.MINIO_REGION,
    )


def object_key(firm_id: str, document_id: str) -> str:
    """Opaque storage key. Never embed client name, SSN, or amounts."""
    return f"firm/{firm_id}/doc/{document_id}.bin"


def object_aad(firm_id: str, document_id: str) -> bytes:
    """AAD binds ciphertext to the tenant + document ID — prevents swap attacks."""
    return f"firm={firm_id};doc={document_id}".encode("utf-8")
