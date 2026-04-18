"""
Email models and adapter for Postmark integration.

Handles outbound transactional emails for dependency reminders.
"""
from __future__ import annotations

import uuid

from django.db import models
from django.utils import timezone

from core.models import AuditLog, Firm, TenantModel


class EmailLog(TenantModel):
    """Log of all outbound emails for audit trail."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    to_email = models.EmailField(help_text="Recipient email address (PII, encrypted)")
    to_name = models.CharField(
        max_length=255, help_text="Recipient name (PII, encrypted)"
    )
    template_id = models.CharField(
        max_length=100, help_text="Postmark template ID"
    )
    template_alias = models.CharField(
        max_length=100, help_text="Postmark template alias"
    )
    subject = models.CharField(
        max_length=255, help_text="Email subject (PII, encrypted)"
    )
    postmark_message_id = models.CharField(
        max_length=255,
        unique=True,
        help_text="Postmark message ID for idempotency",
    )
    status = models.CharField(
        max_length=20,
        default="queued",
        help_text="Email status: queued, sent, delivered, bounced, etc.",
    )
    sent_at = models.DateTimeField(null=True, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["postmark_message_id"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"Email to {self.to_name} ({self.status})"
