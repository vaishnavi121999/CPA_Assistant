"""
Integration tests for M3 manual client reporting.

Tests:
- Draft/final transition is one-way
- Amendment chain preserves history
- Skills update is proposal-only
- PII safety in SkillsDoc generation
"""
from __future__ import annotations

import pytest
from django.utils import timezone

from core.models import Firm
from reports.models import ReportDraft, ReportVersion, SkillsDoc
from agents.learning import (
    assert_pii_safe,
    propose_skills_update,
    LearningEvent,
    ReportEdit,
)
from tests.conftest import rls_bypass_for_test_setup


@pytest.mark.django_db
def test_draft_final_transition_one_way(rls_bypass_for_test_setup):
    """Test that draft/final transition is one-way (cannot unfinalize)."""
    from clients.models import Client

    firm = Firm.objects.create(name="Test Firm")
    client = Client.objects.create(firm=firm, slug="client-001", name_ct=b"\x00")
    user = firm.users.create(email="test@example.com", username="test")

    draft = ReportDraft.objects.create(
        firm=firm,
        client=client,
        template="tax_summary",
        content="# Test Report",
        status=ReportDraft.Status.DRAFT,
    )

    # Finalize the draft
    version = draft.finalize(user)

    # Verify draft status changed
    draft.refresh_from_db()
    assert draft.status == ReportDraft.Status.FINALIZED
    assert draft.finalized_at is not None

    # Verify version was created
    assert version.content == "# Test Report"
    assert version.author == user

    # Verify cannot finalize again
    with pytest.raises(ValueError):
        draft.finalize(user)


@pytest.mark.django_db
def test_amendment_chain_preserves_history(rls_bypass_for_test_setup):
    """Test that amendment chain preserves history."""
    from clients.models import Client

    firm = Firm.objects.create(name="Test Firm")
    client = Client.objects.create(firm=firm, slug="client-001", name_ct=b"\x00")
    user = firm.users.create(email="test@example.com", username="test")

    draft = ReportDraft.objects.create(
        firm=firm,
        client=client,
        template="tax_summary",
        content="# Original Report",
        status=ReportDraft.Status.DRAFT,
    )

    # Finalize
    version1 = draft.finalize(user)

    # Create amendment
    version2 = draft.amend(user, "# Amended Report")

    # Verify amendment chain
    assert version2.amendment_of == version1
    assert version1.content == "# Original Report"
    assert version2.content == "# Amended Report"

    # Verify both versions exist
    assert draft.versions.count() == 2


@pytest.mark.django_db
def test_skills_doc_proposal_only(rls_bypass_for_test_setup):
    """Test that skills doc updates are proposal-only (never auto-applied)."""
    firm = Firm.objects.create(name="Test Firm")
    user = firm.users.create(email="test@example.com", username="test")

    # Create proposed skills doc
    skills_doc = SkillsDoc.objects.create(
        firm=firm,
        version=1,
        content="# Proposed Skills",
        status=SkillsDoc.Status.PROPOSED,
        proposed_by=user,
    )

    # Verify it starts as proposed
    assert skills_doc.status == SkillsDoc.Status.PROPOSED
    assert skills_doc.approved_by is None
    assert skills_doc.approved_at is None

    # Approve it
    skills_doc.approve(user)

    # Verify it's now active
    skills_doc.refresh_from_db()
    assert skills_doc.status == SkillsDoc.Status.ACTIVE
    assert skills_doc.approved_by == user
    assert skills_doc.approved_at is not None


@pytest.mark.django_db
def test_pii_safety_assertion(rls_bypass_for_test_setup):
    """Test that PII safety assertion blocks PII patterns."""
    # Safe content
    safe_content = "# Safe content\nNo PII here."
    assert_pii_safe(safe_content)  # Should not raise

    # Unsafe content with SSN pattern
    unsafe_content = "# Unsafe\nSSN: 123-45-6789"
    with pytest.raises(AssertionError):
        assert_pii_safe(unsafe_content)


@pytest.mark.django_db(transaction=True)
def test_skills_doc_version_monotonic(rls_bypass_for_test_setup):
    """Test that skills doc versions are monotonically increasing."""
    firm = Firm.objects.create(name="Test Firm")
    user = firm.users.create(email="test@example.com", username="test")

    SkillsDoc.objects.create(
        firm=firm, version=1, content="# Skills v1", status=SkillsDoc.Status.ACTIVE
    )

    # Create version 2
    skills_doc2 = SkillsDoc.objects.create(
        firm=firm, version=2, content="# Skills v2", status=SkillsDoc.Status.PROPOSED, proposed_by=user
    )

    assert skills_doc2.version == 2

    # Cannot create duplicate version
    with pytest.raises(Exception):  # IntegrityError
        SkillsDoc.objects.create(
            firm=firm,
            version=2,
            content="# Skills v2 duplicate",
            status=SkillsDoc.Status.PROPOSED,
        )


@pytest.mark.django_db
def test_report_generation(rls_bypass_for_test_setup):
    """Test that report generation produces structured output."""
    from clients.models import Client
    from agents.reporting import generate_report

    firm = Firm.objects.create(name="Test Firm")
    client = Client.objects.create(firm=firm, slug="client-001", name_ct=b"\x00")

    context = {
        "w2_wages": "50000",
        "interest_income": "500",
    }

    report = generate_report(
        client=client, template="tax_summary", tax_year=2025, context=context
    )

    # Verify report structure
    assert "Tax Summary for client-001" in report
    assert "**Tax Year:** 2025" in report
    assert "W-2 Wages: $50000" in report


@pytest.mark.django_db
def test_learning_capture_m3(rls_bypass_for_test_setup):
    """Test that M3 learning captures report edits."""
    from agents.learning import capture_report_edit

    original = "Original passage"
    rewritten = "Rewritten passage"

    edit = capture_report_edit(
        original_passage=original,
        rewritten_passage=rewritten,
        action="rewritten",
        template="tax_summary",
        tax_year=2025,
    )

    assert edit.original_passage == original
    assert edit.rewritten_passage == rewritten
    assert edit.action == "rewritten"
    assert edit.template == "tax_summary"
    assert edit.tax_year == 2025


@pytest.mark.django_db
def test_skills_proposal_generation(rls_bypass_for_test_setup):
    """Test that skills proposal generates from learning events."""
    field_events = [
        LearningEvent(
            field_key="box_1_wages",
            original_value="50000",
            edited_value="51000",
            action="edited",
            form_kind="w2",
            tax_year=2025,
        )
    ]

    report_events = [
        ReportEdit(
            original_passage="Income: $50000",
            rewritten_passage="Income: $51000",
            action="rewritten",
            template="tax_summary",
            tax_year=2025,
        )
    ]

    current_skills = "# Current Skills\n\n## Extraction Patterns"

    proposal = propose_skills_update(field_events, report_events, current_skills)

    # Verify proposal includes current skills
    assert "# Current Skills" in proposal
    assert "## Proposed Updates" in proposal
    assert "1 field edits" in proposal
    assert "1 report rewrites" in proposal
