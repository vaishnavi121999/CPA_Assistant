"""
Celery tasks for dependency reminder scheduling.

Handles recurring reminders with DST transitions, weekend/holiday skip rules.
"""
from __future__ import annotations

import secrets
from datetime import datetime, time, timezone as dt_timezone
from zoneinfo import ZoneInfo

from celery import shared_task
from django.utils import timezone

from .models import Reminder, ReminderSchedule


@shared_task
def fire_due_reminders():
    """
    Celery Beat task: fire all reminders that are due.

    Handles DST transitions, weekend/holiday skips, and quiet hours.
    """
    now = timezone.now()
    due_reminders = Reminder.objects.filter(
        next_fire_at__lte=now, sent_at__isnull=True
    ).select_related("dependency", "schedule", "dependency__client")

    for reminder in due_reminders:
        schedule = reminder.schedule

        if schedule:
            # Check if we should skip this fire time
            if _should_skip_fire(reminder.next_fire_at, schedule):
                # Calculate next fire time and skip this one
                reminder.next_fire_at = _calculate_next_fire_time(
                    reminder.next_fire_at, schedule
                )
                reminder.save()
                continue

        # Send the reminder email
        if reminder.kind == Reminder.Kind.ONE_SHOT:
            from emails.postmark import PostmarkAdapter
            from core.encryption import decrypt_field

            adapter = PostmarkAdapter()
            client = reminder.dependency.client

            # Decrypt client email
            to_email = decrypt_field(client.email_encrypted, client.id)
            to_name = client.slug

            # Send email via Postmark
            adapter.send_dependency_request(
                to_email=to_email,
                to_name=to_name,
                client_slug=client.slug,
                dependency_kind=reminder.dependency.kind,
                tax_year=reminder.dependency.tax_year,
                idempotency_key=reminder.idempotency_key,
            )

            # Mark as sent
            reminder.sent_at = timezone.now()
            reminder.save()

        # If recurring, schedule next fire
        if reminder.kind == Reminder.Kind.RECURRING and schedule:
            reminder.next_fire_at = _calculate_next_fire_time(now, schedule)
            reminder.sent_at = None  # Reset sent_at for next fire
            reminder.save()


def _should_skip_fire(fire_at: datetime, schedule: ReminderSchedule) -> bool:
    """
    Check if a reminder fire time should be skipped based on schedule rules.
    """
    tz = ZoneInfo(schedule.timezone)
    fire_at_local = fire_at.astimezone(tz)

    # Check weekend skip
    if schedule.skip_weekends and fire_at_local.weekday() >= 5:  # Sat=5, Sun=6
        return True

    # Check quiet hours (handles overnight spans like 6 PM to 9 AM)
    if schedule.quiet_hours_start and schedule.quiet_hours_end:
        fire_time = fire_at_local.time()
        start = schedule.quiet_hours_start
        end = schedule.quiet_hours_end

        if start < end:
            # Same day span (e.g., 9 AM to 5 PM)
            if start <= fire_time <= end:
                return True
        else:
            # Overnight span (e.g., 6 PM to 9 AM)
            if fire_time >= start or fire_time <= end:
                return True

    # Check holiday skip using python-holidays
    if schedule.skip_holidays:
        import holidays

        us_holidays = holidays.US(years=fire_at_local.year)
        if fire_at_local.date() in us_holidays:
            return True

    return False


def _calculate_next_fire_time(
    current_fire: datetime, schedule: ReminderSchedule
) -> datetime:
    """
    Calculate the next fire time based on the schedule's cron expression.

    For M2, we use a simplified cadence-based approach.
    In production, this would parse the cron expression using croniter.
    """
    tz = ZoneInfo(schedule.timezone)
    current_local = current_fire.astimezone(tz)

    # Simple cadence parsing for M2
    cadence = schedule.cadence.lower()

    if cadence == "daily":
        next_fire = current_local + timezone.timedelta(days=1)
    elif cadence == "weekly":
        next_fire = current_local + timezone.timedelta(weeks=1)
    elif cadence == "biweekly":
        next_fire = current_local + timezone.timedelta(weeks=2)
    else:
        # Default to daily
        next_fire = current_local + timezone.timedelta(days=1)

    # Ensure we're not in quiet hours
    if schedule.quiet_hours_start and schedule.quiet_hours_end:
        next_time = next_fire.time()
        if schedule.quiet_hours_start <= next_time <= schedule.quiet_hours_end:
            # Move to after quiet hours
            next_fire = next_fire.replace(
                hour=schedule.quiet_hours_end.hour,
                minute=schedule.quiet_hours_end.minute,
                second=0,
            )

    # Skip weekends if configured
    if schedule.skip_weekends and next_fire.weekday() >= 5:
        # Move to Monday
        days_to_monday = 7 - next_fire.weekday()
        next_fire = next_fire + timezone.timedelta(days=days_to_monday)

    return next_fire.astimezone(dt_timezone.utc)
