"""
Integration tests for M2 dependency tracking.

Tests:
- DST transition handling
- Weekend/holiday skip rules
- Idempotent reminder sends
- Cross-tenant reminder isolation
- Time-entry rollup correctness
"""
from __future__ import annotations

import pytest
from django.utils import timezone
from zoneinfo import ZoneInfo

from core.models import Firm
from dependencies.models import Dependency, Reminder, ReminderSchedule, TimeEntry
from dependencies.tasks import _calculate_next_fire_time, _should_skip_fire
from tests.conftest import rls_bypass_for_test_setup


@pytest.mark.django_db
def test_auto_reminder_created_on_dependency(rls_bypass_for_test_setup):
    """Test that a reminder is auto-created when a dependency is created."""
    from clients.models import Client

    firm = Firm.objects.create(name="Test Firm")
    client = Client.objects.create(firm=firm, slug="client-001", name_ct=b"\x00")

    dep = Dependency.objects.create(
        firm=firm,
        client=client,
        kind="w2",
        tax_year=2025,
        status=Dependency.Status.PENDING,
    )

    # Verify reminder was created
    assert dep.reminders.count() == 1
    reminder = dep.reminders.first()
    assert reminder is not None
    assert reminder.kind == Reminder.Kind.ONE_SHOT
    assert reminder.idempotency_key.startswith("reminder_")


@pytest.mark.django_db
def test_reminder_isolation_across_firms(rls_bypass_for_test_setup):
    """Test that reminders are isolated across firms (RLS)."""
    from clients.models import Client

    firm1 = Firm.objects.create(name="Firm 1")
    firm2 = Firm.objects.create(name="Firm 2")

    client1 = Client.objects.create(firm=firm1, slug="client-001", name_ct=b"\x00")
    client2 = Client.objects.create(firm=firm2, slug="client-002", name_ct=b"\x00")

    dep1 = Dependency.objects.create(
        firm=firm1, client=client1, kind="w2", tax_year=2025
    )
    dep2 = Dependency.objects.create(
        firm=firm2, client=client2, kind="w2", tax_year=2025
    )

    # Each firm should see only their own reminders
    reminders_firm1 = Reminder.objects.filter(firm=firm1)
    reminders_firm2 = Reminder.objects.filter(firm=firm2)

    assert reminders_firm1.count() == 1
    assert reminders_firm2.count() == 1
    assert reminders_firm1.first().dependency_id == dep1.id
    assert reminders_firm2.first().dependency_id == dep2.id


@pytest.mark.django_db
def test_weekend_skip_rule(rls_bypass_for_test_setup):
    """Test that reminders skip weekends when configured."""
    from clients.models import Client

    firm = Firm.objects.create(name="Test Firm")
    client = Client.objects.create(firm=firm, slug="client-001", name_ct=b"\x00")

    schedule = ReminderSchedule.objects.create(
        firm=firm,
        name="Weekday Schedule",
        cron_expression="0 9 * * *",
        timezone="America/New_York",
        skip_weekends=True,
    )

    # Saturday (weekday 5 in Python)
    saturday = timezone.now().astimezone(ZoneInfo("America/New_York"))
    while saturday.weekday() != 5:
        saturday += timezone.timedelta(days=1)

    assert _should_skip_fire(saturday, schedule) is True

    # Monday (weekday 0)
    monday = saturday + timezone.timedelta(days=2)
    assert _should_skip_fire(monday, schedule) is False


@pytest.mark.django_db
def test_quiet_hours_skip_rule(rls_bypass_for_test_setup):
    """Test that reminders skip quiet hours when configured."""
    from clients.models import Client
    from datetime import time, datetime

    firm = Firm.objects.create(name="Test Firm")
    client = Client.objects.create(firm=firm, slug="client-001", name_ct=b"\x00")

    # Use same-day quiet hours (9 AM to 5 PM) for simpler testing
    # Disable weekend skip to isolate quiet hours logic
    schedule = ReminderSchedule.objects.create(
        firm=firm,
        name="Quiet Hours Schedule",
        cron_expression="0 9 * * *",
        timezone="America/New_York",
        quiet_hours_start=time(9, 0),  # 9 AM
        quiet_hours_end=time(17, 0),  # 5 PM
        skip_weekends=False,
    )

    # Use a specific weekday (Monday, April 20, 2026)
    base_dt = datetime(2026, 4, 20, 12, 0, 0, tzinfo=ZoneInfo("America/New_York"))

    # During quiet hours (12 PM)
    assert _should_skip_fire(base_dt, schedule) is True

    # Outside quiet hours (8 AM) - before quiet hours start
    morning = base_dt.replace(hour=8, minute=0)
    assert _should_skip_fire(morning, schedule) is False

    # Outside quiet hours (6 PM) - after quiet hours end
    evening = base_dt.replace(hour=18, minute=0)
    assert _should_skip_fire(evening, schedule) is False


@pytest.mark.django_db
def test_dst_transition_handling(rls_bypass_for_test_setup):
    """Test that reminder scheduling handles DST transitions correctly."""
    from clients.models import Client

    firm = Firm.objects.create(name="Test Firm")
    client = Client.objects.create(firm=firm, slug="client-001", name_ct=b"\x00")

    schedule = ReminderSchedule.objects.create(
        firm=firm,
        name="Daily Schedule",
        cron_expression="0 9 * * *",
        timezone="America/New_York",
        skip_weekends=False,
    )

    # Test calculation across DST boundary (simplified)
    current = timezone.now().astimezone(ZoneInfo("America/New_York"))
    next_fire = _calculate_next_fire_time(current, schedule)

    # Should be approximately 24 hours later (accounting for DST)
    delta = next_fire - current
    assert 23 * 3600 <= delta.total_seconds() <= 25 * 3600  # 23-25 hours


@pytest.mark.django_db
def test_time_entry_rollup(rls_bypass_for_test_setup):
    """Test that time entry rollups are calculated correctly."""
    from clients.models import Client
    from core.models import User

    firm = Firm.objects.create(name="Test Firm")
    client = Client.objects.create(firm=firm, slug="client-001", name_ct=b"\x00")
    accountant = User.objects.create(
        firm=firm, email="accountant@example.com", username="accountant"
    )

    dep = Dependency.objects.create(
        firm=firm, client=client, kind="w2", tax_year=2025
    )

    # Create time entries
    start1 = timezone.now() - timezone.timedelta(hours=2)
    end1 = start1 + timezone.timedelta(minutes=30)

    TimeEntry.objects.create(
        firm=firm,
        dependency=dep,
        accountant=accountant,
        activity=TimeEntry.Activity.FOLLOW_UP,
        started_at=start1,
        ended_at=end1,
    )

    # Verify duration calculation
    entry = TimeEntry.objects.first()
    assert entry is not None
    assert entry.duration_minutes == 30


@pytest.mark.django_db(transaction=True)
def test_idempotency_key_uniqueness(rls_bypass_for_test_setup):
    """Test that reminder idempotency keys are unique."""
    from clients.models import Client
    import secrets

    firm = Firm.objects.create(name="Test Firm")
    client = Client.objects.create(firm=firm, slug="client-001", name_ct=b"\x00")

    dep = Dependency.objects.create(
        firm=firm, client=client, kind="w2", tax_year=2025
    )

    # Delete auto-created reminder to test uniqueness manually
    dep.reminders.all().delete()

    # Create a reminder with a specific idempotency key
    idempotency_key = f"test_key_{secrets.token_hex(16)}"
    Reminder.objects.create(
        firm=firm,
        dependency=dep,
        kind=Reminder.Kind.ONE_SHOT,
        next_fire_at=timezone.now() + timezone.timedelta(days=1),
        idempotency_key=idempotency_key,
    )

    # Try to create another reminder with same idempotency key (should fail)
    with pytest.raises(Exception):  # IntegrityError
        Reminder.objects.create(
            firm=firm,
            dependency=dep,
            kind=Reminder.Kind.ONE_SHOT,
            next_fire_at=timezone.now() + timezone.timedelta(days=2),
            idempotency_key=idempotency_key,
        )


@pytest.mark.django_db
def test_future_dependency_prediction(rls_bypass_for_test_setup):
    """Test that future dependency prediction works correctly."""
    from agents.dependency.future import ClientProfile, suggest_future_dependencies

    profile = ClientProfile(
        slug="test-client",
        tax_year=2025,
        has_schedule_c=True,
        has_investment_income=False,
        has_rental_income=False,
        has_foreign_income=False,
        prior_year_dependencies=[],  # No prior dependencies to trigger suggestions
    )

    suggestions = suggest_future_dependencies(profile)

    # Should suggest W-2 (standard) and bank statements (Schedule C)
    kinds = [s.kind for s in suggestions]
    assert "w2" in kinds
    assert "bank_statement_q1" in kinds or "bank_statement_q4" in kinds

    # Should have confidence scores
    for suggestion in suggestions:
        assert 0.0 <= suggestion.confidence <= 1.0
