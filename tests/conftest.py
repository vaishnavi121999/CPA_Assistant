"""
pytest configuration for integration tests.

Provides fixtures to handle RLS bypass for test setup.
"""
from __future__ import annotations

import pytest
from django.db import connection


@pytest.fixture(scope="function")
def rls_bypass_for_test_setup():
    """
    Temporarily disable RLS for firm table during test setup.
    This allows tests to create Firm objects without the chicken-and-egg
    problem of needing to set app.current_firm_id before the firm exists.

    Only applies to tests marked with django_db or transactional_db.
    """
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE firm DISABLE ROW LEVEL SECURITY;")
    yield
    with connection.cursor() as cur:
        cur.execute("ALTER TABLE firm ENABLE ROW LEVEL SECURITY;")
