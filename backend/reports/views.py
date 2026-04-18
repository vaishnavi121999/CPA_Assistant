"""
DRF views for M3 reports API.
"""
from __future__ import annotations

from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from api.viewsets import FirmScopedViewSet
from .models import ReportDraft, ReportVersion, SkillsDoc
from .serializers import (
    ReportDraftSerializer,
    ReportVersionSerializer,
    SkillsDocSerializer,
)


class ReportDraftViewSet(FirmScopedViewSet):
    """ViewSet for ReportDraft."""

    queryset = ReportDraft.objects.all()
    serializer_class = ReportDraftSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        client_id = self.request.query_params.get("client_id")
        if client_id:
            qs = qs.filter(client_id=client_id)
        draft_status = self.request.query_params.get("status")
        if draft_status:
            qs = qs.filter(status=draft_status)
        return qs

    @action(detail=True, methods=["post"], url_path="finalize")
    def finalize(self, request, pk=None):
        """Finalize this draft by creating an immutable ReportVersion snapshot."""
        draft = self.get_object()
        if draft.status != ReportDraft.Status.DRAFT:
            return Response({"error": "only draft reports can be finalized"}, status=status.HTTP_400_BAD_REQUEST)
        version = draft.finalize(request.user)
        serializer = ReportVersionSerializer(version)
        return Response(serializer.data)

    @action(detail=True, methods=["post"], url_path="amend")
    def amend(self, request, pk=None):
        """Create an amendment to this finalized report."""
        draft = self.get_object()
        new_content = request.data.get("content")
        if not new_content:
            return Response({"error": "content is required"}, status=status.HTTP_400_BAD_REQUEST)
        if draft.status != ReportDraft.Status.FINALIZED:
            return Response({"error": "only finalized reports can be amended"}, status=status.HTTP_400_BAD_REQUEST)
        version = draft.amend(request.user, new_content)
        serializer = ReportVersionSerializer(version)
        return Response(serializer.data)


class ReportVersionViewSet(FirmScopedViewSet):
    """ViewSet for ReportVersion (read-only)."""

    queryset = ReportVersion.objects.all()
    serializer_class = ReportVersionSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        draft_id = self.request.query_params.get("draft_id")
        if draft_id:
            qs = qs.filter(draft_id=draft_id)
        return qs


class SkillsDocViewSet(FirmScopedViewSet):
    """ViewSet for SkillsDoc."""

    queryset = SkillsDoc.objects.all()
    serializer_class = SkillsDocSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        doc_status = self.request.query_params.get("status")
        if doc_status:
            qs = qs.filter(status=doc_status)
        return qs

    @action(detail=True, methods=["post"], url_path="approve")
    def approve(self, request, pk=None):
        """Approve this skills doc proposal."""
        skills_doc = self.get_object()
        if skills_doc.status != SkillsDoc.Status.PROPOSED:
            return Response({"error": "only proposed skills docs can be approved"}, status=status.HTTP_400_BAD_REQUEST)
        skills_doc.approve(request.user)
        serializer = SkillsDocSerializer(skills_doc)
        return Response(serializer.data)
