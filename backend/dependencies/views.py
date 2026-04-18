"""
DRF views for dependency tracking API.
"""
from __future__ import annotations

from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response

from .models import Dependency, Reminder, ReminderSchedule, TimeEntry
from .serializers import (
    DependencyCreateSerializer,
    DependencySerializer,
    DependencyUpdateSerializer,
    ReminderScheduleSerializer,
    ReminderSerializer,
    TimeEntrySerializer,
)


class DependencyViewSet(viewsets.ModelViewSet):
    """ViewSet for Dependency model."""

    queryset = Dependency.objects.select_related("client").prefetch_related(
        "reminders", "time_entries"
    )

    def get_serializer_class(self):
        if self.action == "create":
            return DependencyCreateSerializer
        elif self.action in ["update", "partial_update"]:
            return DependencyUpdateSerializer
        return DependencySerializer

    def get_queryset(self):
        """Filter by firm (tenant isolation) and optionally by client."""
        qs = super().get_queryset()
        user = self.request.user
        if not user.is_authenticated or user.firm_id is None:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("no firm scope")
        qs = qs.filter(firm_id=user.firm_id)
        client_id = self.request.query_params.get("client_id")
        if client_id:
            qs = qs.filter(client_id=client_id)
        return qs

    def perform_create(self, serializer):
        serializer.save(firm=self.request.user.firm)

    @action(detail=True, methods=["post"], url_path="send-email")
    def send_email(self, request, pk=None):
        """
        One-click client email: send a templated request email.
        No PII beyond client's own name + requested doc kind.
        """
        import secrets

        from core.encryption import decrypt_str
        from emails.models import EmailLog
        from emails.postmark import PostmarkAdapter

        dependency = self.get_object()
        client = dependency.client

        # Decrypt client email from encrypted field
        to_email = decrypt_str(bytes(client.email_ct), aad=client.slug.encode()) if client.email_ct else ""
        to_name = client.slug

        # Generate idempotency key
        idempotency_key = f"dep_request_{dependency.id}_{secrets.token_hex(16)}"

        # Send via Postmark
        adapter = PostmarkAdapter()
        result = adapter.send_dependency_request(
            to_email=to_email,
            to_name=to_name,
            client_slug=client.slug,
            dependency_kind=dependency.kind,
            tax_year=dependency.tax_year,
            due_date=dependency.due_at.strftime("%Y-%m-%d") if dependency.due_at else None,
            idempotency_key=idempotency_key,
        )

        # Log to audit trail
        EmailLog.objects.create(
            firm=dependency.firm,
            to_email=to_email,  # Should be encrypted in production
            to_name=to_name,  # Should be encrypted in production
            template_id="dependency-request",
            template_alias="dependency-request",
            subject=f"Request for {dependency.kind}",
            postmark_message_id=result.message_id or "",
            status="sent" if result.success else "failed",
            error_message=result.error or "",
            sent_at=timezone.now() if result.success else None,
        )

        if result.success:
            return Response(
                {
                    "status": "sent",
                    "dependency_id": str(dependency.id),
                    "client_slug": client.slug,
                    "kind": dependency.kind,
                    "message_id": result.message_id,
                },
                status=status.HTTP_202_ACCEPTED,
            )
        else:
            return Response(
                {
                    "status": "failed",
                    "error": result.error,
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    @action(detail=True, methods=["post"], url_path="start-timer")
    def start_timer(self, request, pk=None):
        """Start a time entry for chasing this dependency."""
        dependency = self.get_object()
        activity = request.data.get("activity", "follow_up")
        notes = request.data.get("notes", "")

        time_entry = TimeEntry.objects.create(
            firm=dependency.firm,
            dependency=dependency,
            accountant=request.user,
            activity=activity,
            started_at=timezone.now(),
            notes=notes,
        )

        return Response(
            TimeEntrySerializer(time_entry).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="stop-timer")
    def stop_timer(self, request, pk=None):
        """Stop the most recent time entry for this dependency."""
        dependency = self.get_object()
        # Get the most recent time entry without ended_at
        time_entry = (
            dependency.time_entries.filter(ended_at__isnull=True)
            .order_by("-started_at")
            .first()
        )

        if not time_entry:
            return Response(
                {"error": "No active time entry found"},
                status=status.HTTP_404_NOT_FOUND,
            )

        time_entry.ended_at = timezone.now()
        time_entry.save()

        return Response(TimeEntrySerializer(time_entry).data)


class ReminderViewSet(viewsets.ModelViewSet):
    """ViewSet for Reminder model."""

    queryset = Reminder.objects.select_related("dependency", "schedule")
    serializer_class = ReminderSerializer

    def get_queryset(self):
        qs = super().get_queryset().filter(firm_id=self.request.user.firm_id)
        dependency_id = self.request.query_params.get("dependency_id")
        if dependency_id:
            qs = qs.filter(dependency_id=dependency_id)
        return qs

    def perform_create(self, serializer):
        serializer.save(firm=self.request.user.firm)


class ReminderScheduleViewSet(viewsets.ModelViewSet):
    """ViewSet for ReminderSchedule model."""

    queryset = ReminderSchedule.objects.all()
    serializer_class = ReminderScheduleSerializer

    def get_queryset(self):
        return super().get_queryset().filter(firm_id=self.request.user.firm_id)

    def perform_create(self, serializer):
        serializer.save(firm=self.request.user.firm)


class TimeEntryViewSet(viewsets.ModelViewSet):
    """ViewSet for TimeEntry model."""

    queryset = TimeEntry.objects.select_related("dependency", "accountant")
    serializer_class = TimeEntrySerializer

    def get_queryset(self):
        qs = super().get_queryset().filter(firm_id=self.request.user.firm_id)
        dependency_id = self.request.query_params.get("dependency_id")
        if dependency_id:
            qs = qs.filter(dependency_id=dependency_id)
        return qs

    def perform_create(self, serializer):
        serializer.save(firm=self.request.user.firm, accountant=self.request.user)
