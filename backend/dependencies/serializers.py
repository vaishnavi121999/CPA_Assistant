"""
DRF serializers for dependency tracking models.
"""
from __future__ import annotations

from rest_framework import serializers

from .models import Dependency, Reminder, ReminderSchedule, TimeEntry


class ReminderScheduleSerializer(serializers.ModelSerializer):
    """Serializer for ReminderSchedule."""

    class Meta:
        model = ReminderSchedule
        fields = [
            "id",
            "name",
            "cron_expression",
            "timezone",
            "quiet_hours_start",
            "quiet_hours_end",
            "skip_weekends",
            "skip_holidays",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class TimeEntrySerializer(serializers.ModelSerializer):
    """Serializer for TimeEntry."""
    
    duration_minutes = serializers.ReadOnlyField()
    accountant_name = serializers.CharField(source="accountant.username", read_only=True)

    class Meta:
        model = TimeEntry
        fields = [
            "id",
            "dependency",
            "accountant",
            "accountant_name",
            "activity",
            "started_at",
            "ended_at",
            "duration_minutes",
            "notes",
            "created_at",
        ]
        read_only_fields = ["id", "duration_minutes", "created_at"]


class ReminderSerializer(serializers.ModelSerializer):
    """Serializer for Reminder."""
    
    schedule_details = ReminderScheduleSerializer(source="schedule", read_only=True)

    class Meta:
        model = Reminder
        fields = [
            "id",
            "dependency",
            "kind",
            "next_fire_at",
            "cadence",
            "schedule",
            "schedule_details",
            "sent_at",
            "idempotency_key",
            "created_at",
        ]
        read_only_fields = ["id", "idempotency_key", "created_at"]


class DependencySerializer(serializers.ModelSerializer):
    """Serializer for Dependency."""
    
    reminders = ReminderSerializer(many=True, read_only=True)
    time_entries = TimeEntrySerializer(many=True, read_only=True)
    client_slug = serializers.CharField(source="client.slug", read_only=True)

    class Meta:
        model = Dependency
        fields = [
            "id",
            "client",
            "client_slug",
            "kind",
            "tax_year",
            "status",
            "due_at",
            "notes",
            "created_at",
            "updated_at",
            "reminders",
            "time_entries",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class DependencyCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating a Dependency (minimal fields)."""

    class Meta:
        model = Dependency
        fields = [
            "client",
            "kind",
            "tax_year",
            "status",
            "due_at",
            "notes",
        ]


class DependencyUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating a Dependency."""

    class Meta:
        model = Dependency
        fields = ["status", "due_at", "notes"]
