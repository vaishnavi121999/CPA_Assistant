"""
DRF base viewset. Every tenant-scoped resource in the API inherits from
`FirmScopedViewSet` so ORM queries are automatically firm-filtered. RLS
at the DB layer catches anything this forgets; belt and suspenders.
"""
from __future__ import annotations

from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied


class FirmScopedViewSet(viewsets.ModelViewSet):
    """
    Subclasses must set `queryset` to a base queryset on a model that has
    a `firm` FK. The `.firm` of the authenticated user bounds every query.
    """

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if not user.is_authenticated or user.firm_id is None:
            raise PermissionDenied("no firm scope")
        return qs.filter(firm_id=user.firm_id)

    def perform_create(self, serializer) -> None:
        serializer.save(firm=self.request.user.firm)
