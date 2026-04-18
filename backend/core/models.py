"""
Core tenancy + audit models.

Every tenant-scoped model in the system inherits from `TenantModel` so RLS
policies can key off a single `firm_id` column. AuditLog is append-only:
the app role is denied UPDATE/DELETE at the DB level (see migrations).
"""
from __future__ import annotations

import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models


class Firm(models.Model):
    """A tenant. Every other row in the DB belongs to exactly one firm."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    # Firm-configurable retention window for tax records (default 7y per IRS norms).
    retention_years = models.PositiveSmallIntegerField(default=7)
    timezone = models.CharField(max_length=64, default="America/New_York")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "firm"

    def __str__(self) -> str:
        return self.name


class User(AbstractUser):
    """Firm-scoped user. SSO hook deferred (see M0 open decisions)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    firm = models.ForeignKey(Firm, on_delete=models.PROTECT, related_name="users", null=True, blank=True)
    # Superusers (platform ops) have firm=NULL and bypass RLS via a separate DB role.

    class Meta:
        db_table = "app_user"


class TenantModel(models.Model):
    """Base class for every tenant-scoped table. Adds firm_id for RLS."""

    firm = models.ForeignKey(Firm, on_delete=models.PROTECT, related_name="+")

    class Meta:
        abstract = True


class AuditLog(models.Model):
    """
    Append-only audit trail. Writes only. The app DB role is denied
    UPDATE/DELETE on this table (enforced in the migration). Export via
    a privileged read-only role for retention / compliance review.
    """

    ACTION_CHOICES = [
        ("read", "read"),
        ("create", "create"),
        ("update", "update"),
        ("delete", "delete"),
        ("email_send", "email_send"),
        ("export", "export"),
        ("login", "login"),
        ("mfa_challenge", "mfa_challenge"),
    ]

    id = models.BigAutoField(primary_key=True)
    occurred_at = models.DateTimeField(auto_now_add=True, db_index=True)
    firm = models.ForeignKey(Firm, on_delete=models.PROTECT, related_name="+", null=True)
    actor = models.ForeignKey(User, on_delete=models.PROTECT, related_name="+", null=True)
    action = models.CharField(max_length=32, choices=ACTION_CHOICES)
    # Opaque identifier for the target row (e.g. client UUID, document UUID).
    # NEVER store names, SSNs, amounts, or document text here.
    target_type = models.CharField(max_length=64)
    target_id = models.CharField(max_length=64)
    # Arbitrary structured metadata — MUST be scrubbed of PII before write.
    # See core.redaction.assert_pii_safe used by the logger helpers.
    context = models.JSONField(default=dict)

    class Meta:
        db_table = "audit_log"
        indexes = [
            models.Index(fields=["firm", "occurred_at"]),
            models.Index(fields=["target_type", "target_id"]),
        ]
