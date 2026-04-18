import base64
import os

import pytest
from django.test import override_settings

from core import encryption


@pytest.fixture(autouse=True)
def _local_key(settings):
    settings.KMS_PROVIDER = "local"
    settings.KMS_LOCAL_KEY_B64 = base64.b64encode(os.urandom(32)).decode()


def test_roundtrip():
    blob = encryption.encrypt_str("taxpayer secret")
    assert encryption.decrypt_str(blob) == "taxpayer secret"


def test_aad_binding_prevents_swap():
    a = encryption.encrypt(b"A", aad=b"client=1")
    with pytest.raises(Exception):
        encryption.decrypt(a, aad=b"client=2")


def test_ciphertext_is_versioned():
    blob = encryption.encrypt_str("x")
    assert blob[0] == 1  # version byte
