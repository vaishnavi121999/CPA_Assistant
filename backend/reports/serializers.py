"""
DRF serializers for M3 report models.
"""
from __future__ import annotations

from rest_framework import serializers

from .models import ReportDraft, ReportVersion, SkillsDoc


class ReportDraftSerializer(serializers.ModelSerializer):
    """Serializer for ReportDraft."""

    class Meta:
        model = ReportDraft
        fields = [
            "id",
            "client",
            "client_slug",
            "template",
            "content",
            "status",
            "created_at",
            "updated_at",
            "finalized_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "finalized_at"]

    client_slug = serializers.CharField(source="client.slug", read_only=True)


class ReportVersionSerializer(serializers.ModelSerializer):
    """Serializer for ReportVersion."""

    class Meta:
        model = ReportVersion
        fields = [
            "id",
            "draft",
            "draft_template",
            "draft_client_slug",
            "amendment_of",
            "author",
            "author_email",
            "content_hash",
            "content",
            "generated_at",
        ]
        read_only_fields = ["id", "content_hash", "generated_at"]

    draft_template = serializers.CharField(source="draft.template", read_only=True)
    draft_client_slug = serializers.CharField(source="draft.client.slug", read_only=True)
    author_email = serializers.CharField(source="author.email", read_only=True)


class SkillsDocSerializer(serializers.ModelSerializer):
    """Serializer for SkillsDoc."""

    class Meta:
        model = SkillsDoc
        fields = [
            "id",
            "version",
            "content",
            "status",
            "proposed_by",
            "proposed_by_email",
            "approved_by",
            "approved_by_email",
            "approved_at",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    proposed_by_email = serializers.CharField(source="proposed_by.email", read_only=True)
    approved_by_email = serializers.CharField(source="approved_by.email", read_only=True)
