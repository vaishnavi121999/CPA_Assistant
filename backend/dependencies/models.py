"""
Dependency tracking models for M2.

Tracks client document dependencies, reminders, and time spent chasing documents.
"""
from __future__ import annotations

import uuid

from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from core.models import TenantModel


class Dependency(TenantModel):
    """A document or information needed from a client for a given tax year."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        REQUESTED = "requested", "Requested"
        RECEIVED = "received", "Received"
        COMPLETE = "complete", "Complete"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(
        "clients.Client",
        on_delete=models.CASCADE,
        related_name="dependencies",
    )
    kind = models.CharField(
        max_length=100,
        help_text="Document kind (e.g., 'w2', '1099_int', 'bank_statement_q4')",
    )
    tax_year = models.IntegerField(help_text="Tax year (e.g., 2025)")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    due_at = models.DateTimeField(
        help_text="When this dependency is due",
        null=True,
        blank=True,
    )
    notes = models.TextField(
        blank=True,
        help_text="Accountant notes about this dependency",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [["client", "kind", "tax_year"]]
        ordering = ["due_at", "created_at"]

    def __str__(self):
        return f"{self.kind} for {self.client.slug} ({self.tax_year})"


class Reminder(TenantModel):
    """Reminder for a dependency, either one-shot or recurring."""

    class Kind(models.TextChoices):
        ONE_SHOT = "one_shot", "One-shot"
        RECURRING = "recurring", "Recurring"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dependency = models.ForeignKey(
        Dependency,
        on_delete=models.CASCADE,
        related_name="reminders",
    )
    kind = models.CharField(
        max_length=20,
        choices=Kind.choices,
        default=Kind.ONE_SHOT,
    )
    next_fire_at = models.DateTimeField(
        help_text="Next time this reminder should fire",
    )
    cadence = models.CharField(
        max_length=100,
        blank=True,
        help_text="Cadence for recurring reminders (e.g., 'daily', 'weekly')",
    )
    schedule = models.ForeignKey(
        "ReminderSchedule",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reminders",
        help_text="Reference to ReminderSchedule for recurring reminders",
    )
    sent_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="When this reminder was last sent",
    )
    idempotency_key = models.CharField(
        max_length=255,
        unique=True,
        help_text="Idempotency key to prevent duplicate sends",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["next_fire_at"]

    def __str__(self):
        return f"{self.kind} reminder for {self.dependency}"


class ReminderSchedule(TenantModel):
    """Schedule for recurring reminders with timezone and quiet hours support."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=200)
    cron_expression = models.CharField(
        max_length=100,
        help_text="Cron expression for when reminders should fire",
    )
    cadence = models.CharField(
        max_length=100,
        default="daily",
        help_text="Simple cadence: daily, weekly, biweekly (for M2)",
    )
    timezone = models.CharField(
        max_length=50,
        default="America/New_York",
        help_text="Timezone for schedule (IANA format)",
    )
    quiet_hours_start = models.TimeField(
        null=True,
        blank=True,
        help_text="Start of quiet hours (no reminders sent)",
    )
    quiet_hours_end = models.TimeField(
        null=True,
        blank=True,
        help_text="End of quiet hours",
    )
    skip_weekends = models.BooleanField(
        default=True,
        help_text="Skip weekends when firing reminders",
    )
    skip_holidays = models.BooleanField(
        default=True,
        help_text="Skip holidays when firing reminders",
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class TimeEntry(TenantModel):
    """Time spent by accountants chasing dependencies."""

    class Activity(models.TextChoices):
        REMINDER_SENT = "reminder_sent", "Reminder sent"
        FOLLOW_UP = "follow_up", "Follow-up call/email"
        DOCUMENT_RECEIVED = "document_received", "Document received"
        REVIEW = "review", "Review"
        OTHER = "other", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dependency = models.ForeignKey(
        Dependency,
        on_delete=models.CASCADE,
        related_name="time_entries",
    )
    accountant = models.ForeignKey(
        "core.User",
        on_delete=models.SET_NULL,
        null=True,
        related_name="time_entries",
    )
    activity = models.CharField(
        max_length=30,
        choices=Activity.choices,
    )
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    notes = models.TextField(
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-started_at"]

    @property
    def duration_minutes(self) -> int | None:
        """Duration in minutes if ended_at is set."""
        if self.ended_at:
            delta = self.ended_at - self.started_at
            return int(delta.total_seconds() / 60)
        return None

    def __str__(self):
        return f"{self.activity} for {self.dependency} by {self.accountant}"


@receiver(post_save, sender=Dependency)
def create_initial_reminder(sender, instance, created, **kwargs):
    """
    Auto-create a reminder when a Dependency is created.

    Uses firm-level default cadence (daily at 9am local time by default).
    Overrideable per dependency via Reminder.schedule.
    """
    if created:
        # For M2, we create a one-shot reminder by default.
        # Recurring reminders can be set up via ReminderSchedule in M2.2.c.
        import secrets

        from core.models import Firm

        firm = instance.client.firm
        # Default: send reminder 1 day after creation if not due sooner
        default_fire_at = timezone.now() + timezone.timedelta(days=1)
        if instance.due_at and instance.due_at < default_fire_at:
            default_fire_at = instance.due_at - timezone.timedelta(days=3)

        Reminder.objects.create(
            firm=firm,
            dependency=instance,
            kind=Reminder.Kind.ONE_SHOT,
            next_fire_at=default_fire_at,
            idempotency_key=f"reminder_{instance.id}_{secrets.token_hex(16)}",
        )

