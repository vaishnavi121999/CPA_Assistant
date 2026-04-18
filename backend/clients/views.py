"""
DRF viewset for Client — firm-scoped list/detail + agent actions.
Slug is the only plaintext field surfaced; name and email stay encrypted.
"""
from __future__ import annotations

import logging

from django.conf import settings
from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.response import Response

from api.viewsets import FirmScopedViewSet
from core.audit import record as audit
from documents.models import Document, ExtractedField

from .models import Client

logger = logging.getLogger(__name__)


class ClientSerializer(serializers.ModelSerializer):
    class Meta:
        model = Client
        fields = ["id", "slug", "entity_type", "filing_status", "state", "created_at"]
        read_only_fields = ["id", "created_at"]


class ClientViewSet(FirmScopedViewSet):
    queryset = Client.objects.all()
    serializer_class = ClientSerializer
    http_method_names = ["get", "post", "head", "options"]

    def get_queryset(self):
        return super().get_queryset().order_by("slug")

    @action(detail=True, methods=["post"], url_path="suggest-dependencies")
    def suggest_dependencies(self, request, pk=None):
        """
        Call the dependency agent to predict documents this client will need.
        Returns a list of suggestions and optionally creates Dependency records.

        POST body:
          tax_year: int (default current year)
          save: bool (default false — if true, create Dependency records)
        """
        client = self.get_object()
        tax_year = int(request.data.get("tax_year", 2024))
        save_deps = bool(request.data.get("save", False))

        received = list(
            Document.objects.filter(
                firm=client.firm, client=client, tax_year=tax_year
            ).values_list("form_kind", flat=True).distinct()
        )
        prior = list(
            Document.objects.filter(
                firm=client.firm, client=client, tax_year=tax_year - 1
            ).values_list("form_kind", flat=True).distinct()
        )

        from agents.dependency.future import suggest_future_dependencies, ClientProfile
        from documents.tasks_sync import _resolve_model

        profile = ClientProfile(
            slug=client.slug,
            entity_type=client.entity_type,
            filing_status=client.filing_status or "",
            state=client.state or "",
            tax_year=tax_year,
            primary_form="1120-S" if client.entity_type == "business" else "1040",
            received_form_kinds=received,
            prior_year_form_kinds=prior,
        )

        try:
            suggestions = suggest_future_dependencies(
                profile,
                api_key=settings.ANTHROPIC_API_KEY,
                model=_resolve_model(settings.LLM_MODEL),
            )
        except Exception as e:
            logger.error("suggest_dependencies failed for client %s: %s", client.slug, type(e).__name__)
            return Response(
                {"detail": "dependency agent failed", "error": type(e).__name__},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        suggestions_data = [
            {
                "kind": s.kind,
                "confidence": round(s.confidence, 2),
                "reason": s.reason,
                "priority": s.priority if hasattr(s, "priority") else "medium",
            }
            for s in suggestions
        ]

        created_ids: list[str] = []
        if save_deps:
            from dependencies.models import Dependency
            from django.utils import timezone

            for s in suggestions:
                if s.confidence >= 0.5:
                    dep, _ = Dependency.objects.get_or_create(
                        firm=client.firm,
                        client=client,
                        kind=s.kind,
                        tax_year=tax_year,
                        defaults={"status": "pending", "notes": s.reason},
                    )
                    created_ids.append(str(dep.id))

        audit(
            firm=request.user.firm,
            actor=request.user,
            action="agent_suggest_dependencies",
            target_type="client",
            target_id=str(client.id),
            context={"tax_year": tax_year, "suggestion_count": len(suggestions), "saved": save_deps},
        )

        return Response(
            {
                "client_id": str(client.id),
                "tax_year": tax_year,
                "suggestions": suggestions_data,
                "created_dependency_ids": created_ids,
            }
        )

    @action(detail=True, methods=["post"], url_path="generate-report")
    def generate_report(self, request, pk=None):
        """
        Call the report agent to generate a tax summary for this client.
        Creates a ReportDraft record and returns its ID + content.

        POST body:
          tax_year: int (default 2024)
          template: str (default "tax_summary")
        """
        client = self.get_object()
        tax_year = int(request.data.get("tax_year", 2024))
        template = request.data.get("template", "tax_summary")

        # Build financial context from extracted fields.
        fields = ExtractedField.objects.filter(
            firm=client.firm, document__client=client, document__tax_year=tax_year
        ).values("key", "value_text", "value_minor_units")

        context: dict = {}
        for f in fields:
            if "wages" in f["key"] and f["value_minor_units"]:
                context["w2_wages"] = f["value_minor_units"] / 100
            elif "interest" in f["key"] and "box_1" in f["key"] and f["value_minor_units"]:
                context["interest_income"] = f["value_minor_units"] / 100
            elif "dividend" in f["key"] and "ordinary" in f["key"] and f["value_minor_units"]:
                context["dividend_income"] = f["value_minor_units"] / 100
            elif "nec" in f["key"] and f["value_minor_units"]:
                context["nec_income"] = f["value_minor_units"] / 100

        from agents.reporting.generation import generate_report as agent_generate_report
        from documents.tasks_sync import _resolve_model

        try:
            content = agent_generate_report(
                client,
                template,
                tax_year,
                context=context,
                api_key=settings.ANTHROPIC_API_KEY,
                model=_resolve_model(settings.LLM_MODEL),
            )
        except Exception as e:
            logger.error("generate_report failed for client %s: %s", client.slug, type(e).__name__)
            return Response(
                {"detail": "report agent failed", "error": type(e).__name__},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        from reports.models import ReportDraft

        draft = ReportDraft.objects.create(
            firm=client.firm,
            client=client,
            template=template,
            content=content,
        )

        audit(
            firm=request.user.firm,
            actor=request.user,
            action="agent_generate_report",
            target_type="client",
            target_id=str(client.id),
            context={"tax_year": tax_year, "template": template, "draft_id": str(draft.id)},
        )

        return Response(
            {
                "draft_id": str(draft.id),
                "client_id": str(client.id),
                "tax_year": tax_year,
                "template": template,
                "status": draft.status,
                "content": content,
                "content_length": len(content),
            },
            status=status.HTTP_201_CREATED,
        )
