"""
Report models for M3 manual client reporting.

Handles draft reports, immutable versions, and per-firm skills documentation.
"""
from __future__ import annotations

import hashlib
import uuid

from django.db import models
from django.utils import timezone

from core.models import TenantModel


class ReportDraft(TenantModel):
    """Draft report for a client, pending accountant review."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft — Pending Accountant Review"
        FINALIZED = "finalized", "Finalized"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(
        "clients.Client",
        on_delete=models.CASCADE,
        related_name="report_drafts",
    )
    template = models.CharField(
        max_length=100,
        help_text="Report template (e.g., 'tax_summary', 'engagement_letter')",
    )
    content = models.TextField(
        help_text="Report content (markdown format)",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    finalized_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When this draft was finalized",
    )

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["client", "status"]),
            models.Index(fields=["template"]),
        ]

    def __str__(self):
        return f"{self.template} draft for {self.client.slug} ({self.status})"

    def finalize(self, user) -> "ReportVersion":
        """
        Finalize this draft by creating an immutable ReportVersion snapshot.

        Args:
            user: The user who is finalizing the report

        Returns:
            The created ReportVersion
        """
        if self.status != self.Status.DRAFT:
            raise ValueError("Only drafts can be finalized")

        # Create immutable snapshot
        version = ReportVersion.objects.create(
            firm=self.firm,
            draft=self,
            author=user,
            content_hash=ReportVersion.compute_hash(self.content),
            content=self.content,
        )

        # Mark draft as finalized
        self.status = self.Status.FINALIZED
        self.finalized_at = timezone.now()
        self.save()

        return version

    def amend(self, user, new_content: str) -> "ReportVersion":
        """
        Create an amendment to this finalized report.

        Args:
            user: The user creating the amendment
            new_content: The new content for the amendment

        Returns:
            The created ReportVersion (amendment)
        """
        if self.status != self.Status.FINALIZED:
            raise ValueError("Only finalized reports can be amended")

        # Get the latest version
        latest_version = self.versions.order_by("-generated_at").first()

        # Create amendment
        amendment = ReportVersion.objects.create(
            firm=self.firm,
            draft=self,
            amendment_of=latest_version,
            author=user,
            content_hash=ReportVersion.compute_hash(new_content),
            content=new_content,
        )

        return amendment


class ReportVersion(TenantModel):
    """Immutable snapshot of a finalized report."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    draft = models.ForeignKey(
        ReportDraft,
        on_delete=models.CASCADE,
        related_name="versions",
    )
    amendment_of = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="amendments",
        help_text="If this is an amendment, reference to previous version",
    )
    author = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="authored_report_versions",
    )
    content_hash = models.CharField(
        max_length=64,
        help_text="SHA-256 hash of content for integrity verification",
    )
    content = models.TextField(
        help_text="Report content (markdown format) - immutable",
    )
    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-generated_at"]
        indexes = [
            models.Index(fields=["draft", "generated_at"]),
            models.Index(fields=["content_hash"]),
        ]

    def __str__(self):
        return f"Version of {self.draft.template} for {self.draft.client.slug} at {self.generated_at}"

    @classmethod
    def compute_hash(cls, content: str) -> str:
        """Compute SHA-256 hash of content."""
        return hashlib.sha256(content.encode("utf-8")).hexdigest()


class SkillsDoc(TenantModel):
    """Per-firm skills documentation (versioned)."""

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PROPOSED = "proposed", "Proposed — Pending Accountant Approval"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version = models.IntegerField(help_text="Version number (monotonically increasing)")
    content = models.TextField(
        help_text="Skills documentation in markdown format",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PROPOSED,
    )
    proposed_by = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="proposed_skills_docs",
    )
    approved_by = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_skills_docs",
    )
    approved_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When this skills doc was approved",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        unique_together = [["firm", "version"]]
        indexes = [
            models.Index(fields=["firm", "status"]),
        ]

    def __str__(self):
        return f"SkillsDoc v{self.version} ({self.status})"

    def approve(self, user) -> None:
        """Approve this skills doc."""
        self.status = self.Status.ACTIVE
        self.approved_by = user
        self.approved_at = timezone.now()
        self.save()

