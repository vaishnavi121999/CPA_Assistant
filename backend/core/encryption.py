"""
Envelope encryption helpers for PII columns and document blobs.

Dev: a local 32-byte key from env. Prod: swap KMSProvider for AWS/GCP KMS
without touching call sites. All ciphertext is self-describing (version +
nonce prefix) so rotation is additive.
"""
from __future__ import annotations

import base64
import os
import struct
from dataclasses import dataclass
from typing import Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from django.conf import settings

_VERSION = 1
_NONCE_LEN = 12


class KMSProvider(Protocol):
    def data_key(self) -> bytes: ...  # returns a 32-byte key


@dataclass(frozen=True)
class LocalKMS:
    """Dev-only. Reads a base64 32-byte key from env."""

    key_b64: str

    def data_key(self) -> bytes:
        key = base64.b64decode(self.key_b64)
        if len(key) != 32:
            raise RuntimeError("KMS_LOCAL_KEY_B64 must decode to 32 bytes")
        return key


def _provider() -> KMSProvider:
    if settings.KMS_PROVIDER == "local":
        return LocalKMS(settings.KMS_LOCAL_KEY_B64)
    raise RuntimeError(f"Unsupported KMS_PROVIDER: {settings.KMS_PROVIDER}")


def encrypt(plaintext: bytes, *, aad: bytes = b"") -> bytes:
    """Return version || nonce || ciphertext+tag. Associate AAD for binding."""
    key = _provider().data_key()
    nonce = os.urandom(_NONCE_LEN)
    ct = AESGCM(key).encrypt(nonce, plaintext, aad or None)
    return struct.pack("!B", _VERSION) + nonce + ct


def decrypt(blob: bytes, *, aad: bytes = b"") -> bytes:
    if len(blob) < 1 + _NONCE_LEN + 16:
        raise ValueError("ciphertext too short")
    version = blob[0]
    if version != _VERSION:
        raise ValueError(f"unsupported ciphertext version: {version}")
    nonce = blob[1 : 1 + _NONCE_LEN]
    ct = blob[1 + _NONCE_LEN :]
    key = _provider().data_key()
    return AESGCM(key).decrypt(nonce, ct, aad or None)


def encrypt_str(s: str, *, aad: bytes = b"") -> bytes:
    return encrypt(s.encode("utf-8"), aad=aad)


def decrypt_str(blob: bytes, *, aad: bytes = b"") -> str:
    return decrypt(blob, aad=aad).decode("utf-8")
