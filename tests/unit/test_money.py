from __future__ import annotations

from agents.extraction.money import to_minor_units


def test_plain_dollars():
    assert to_minor_units("52340.12") == 5234012


def test_commas_and_symbol():
    assert to_minor_units("$52,340.12") == 5234012


def test_integer_dollars():
    assert to_minor_units("1000") == 100000


def test_empty_and_garbage():
    assert to_minor_units("") is None
    assert to_minor_units("n/a") is None
    assert to_minor_units("-") is None


def test_negative():
    assert to_minor_units("-12.34") == -1234
