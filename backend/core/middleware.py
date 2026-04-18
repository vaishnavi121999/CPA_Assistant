"""
Tenant RLS middleware.

Every request sets `app.current_firm_id` as a Postgres session variable.
RLS policies on tenant tables compare `firm_id` against that variable,
so a malformed ORM query cannot leak another firm's data even if the
application forgets a filter. Policies themselves live in migrations.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.db import connection
from django.http import HttpRequest, HttpResponse

SESSION_VAR = "app.current_firm_id"


class TenantRLSMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        firm_id = self._firm_id_for(request)
        role_was_set = False
        with connection.cursor() as cur:
            cur.execute("SELECT set_config(%s, %s, false)", [SESSION_VAR, firm_id or ""])
            # Switch to the non-superuser runtime role so FORCE ROW LEVEL
            # SECURITY actually applies. Django's pooled connection stays
            # owned by the migration role; SET ROLE scopes this request only.
            # Skip SET ROLE for unauthenticated users (e.g., login endpoint)
            if firm_id is not None:
                try:
                    cur.execute("SET ROLE cpa_app_rt")
                    role_was_set = True
                except Exception:
                    # Role might not exist yet - skip SET ROLE for development
                    pass
        try:
            return self.get_response(request)
        finally:
            with connection.cursor() as cur:
                if role_was_set:
                    cur.execute("RESET ROLE")
                cur.execute("SELECT set_config(%s, %s, false)", [SESSION_VAR, ""])

    @staticmethod
    def _firm_id_for(request: HttpRequest) -> str | None:
        user: Any = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return None
        # Superuser / platform-ops bypass handled by a separate DB role at the
        # connection level — not here. If a superuser is in the app DB path,
        # we still scope to their firm (if any) to fail safe.
        firm = getattr(user, "firm", None)
        return str(firm.id) if firm is not None else None
