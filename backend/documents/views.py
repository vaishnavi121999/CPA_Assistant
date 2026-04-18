"""
DRF endpoints for document ingest + review.

Endpoints (all require authenticated session; firm-scoped via RLS +
FirmScopedViewSet). Per CLAUDE.md rule 7, every mutation is audit-logged.

POST   /api/documents/upload        multipart upload + validation + MinIO put
GET    /api/documents/{id}          document metadata + fields + flags
POST   /api/documents/{id}/fields/{field_id}/review   accept|edit|reject one field
"""
from __future__ import annotations

import uuid

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from clients.models import Client
from core.audit import record as audit

from .models import Document, ExtractedField
from .storage import default_store, object_aad, object_key
from .upload import UploadRejected, validate_upload


from django.views.decorators.csrf import csrf_exempt

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@csrf_exempt
def upload_document(request: Request) -> Response:
    from core.models import User
    
    # Debug logging
    import logging
    logger = logging.getLogger(__name__)
    logger.info(f"Upload request - User ID: {request.user.pk}, User firm_id: {request.user.firm_id}")
    
    # Always reload user with firm to ensure firm relationship is loaded
    try:
        user = User.objects.select_related("firm").get(pk=request.user.pk)
        logger.info(f"Reloaded user - User ID: {user.pk}, User firm_id: {user.firm_id}, User firm: {user.firm}")
        request.user = user
    except Exception as e:
        logger.error(f"Error reloading user: {e}")
        return Response({"detail": f"error loading user: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    if not user.firm_id:
        return Response({"detail": "no firm scope"}, status=status.HTTP_403_FORBIDDEN)

    client_id = request.data.get("client_id")
    tax_year = request.data.get("tax_year")
    form_kind = request.data.get("form_kind", "unknown")
    file = request.FILES.get("file")

    if not (client_id and tax_year and file):
        return Response(
            {"detail": "client_id, tax_year, and file are required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Firm scope enforced by RLS: this will 404 if client belongs to another firm.
    client = get_object_or_404(Client, pk=client_id)

    raw = file.read()
    declared_mime = file.content_type or ""
    try:
        v = validate_upload(raw, declared_mime)
    except UploadRejected as e:
        return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    doc_id = uuid.uuid4()
    key = object_key(str(user.firm_id), str(doc_id))
    default_store().put(key, v.data, aad=object_aad(str(user.firm_id), str(doc_id)))

    # DB insert can fail on the dedup constraint — that's the idempotency guarantee.
    try:
        doc = Document.objects.create(
            id=doc_id,
            firm=user.firm,
            client=client,
            tax_year=int(tax_year),
            form_kind=form_kind,
            storage_key=key,
            sha256=v.sha256,
            size_bytes=v.size,
            mime_type=v.mime,
        )
    except Exception as e:
        # Constraint violation → this exact document already exists for
        # (firm, client, tax_year). Idempotent by design — return 409 and
        # leave the (now-orphan) MinIO object; a scheduled GC deletes it.
        return Response(
            {"detail": "duplicate upload for this client/year", "error": type(e).__name__},
            status=status.HTTP_409_CONFLICT,
        )

    audit(
        firm=user.firm,
        actor=user,
        action="create",
        target_type="document",
        target_id=str(doc.id),
        context={"form_kind": form_kind, "tax_year": int(tax_year), "size": v.size},
    )

    # Trigger async extraction pipeline for PDF documents.
    if doc.mime_type == "application/pdf":
        try:
            from documents.tasks import extract_document_task
            extract_document_task.delay(str(doc.id))
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning("Could not queue extraction task: %s", e)

    return Response(
        {"id": str(doc.id), "status": doc.status, "sha256": doc.sha256},
        status=status.HTTP_201_CREATED,
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def get_document(request: Request, doc_id: str) -> Response:
    doc = get_object_or_404(Document, pk=doc_id)
    fields = list(doc.fields.all().order_by("key"))
    flags = list(doc.flags.all())
    audit(
        firm=request.user.firm,
        actor=request.user,
        action="read",
        target_type="document",
        target_id=str(doc.id),
        context={},
    )
    return Response(
        {
            "id": str(doc.id),
            "client_id": str(doc.client_id),
            "tax_year": doc.tax_year,
            "form_kind": doc.form_kind,
            "status": doc.status,
            "fields": [
                {
                    "id": str(f.id),
                    "key": f.key,
                    "value_text": f.value_text,
                    "value_minor_units": f.value_minor_units,
                    "currency": f.currency,
                    "confidence": f.confidence,
                    "source_page": f.source_page,
                    "source_bbox": f.source_bbox,
                    "review_status": f.review_status,
                    "edited_value_text": f.edited_value_text,
                }
                for f in fields
            ],
            "flags": [
                {
                    "id": str(fl.id),
                    "reason": fl.reason,
                    "severity": fl.severity,
                    "message": fl.message,
                    "field_id": str(fl.field_id) if fl.field_id else None,
                    "resolved": fl.resolved,
                }
                for fl in flags
            ],
        }
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def extract_document_view(request: Request, doc_id: str) -> Response:
    """
    Trigger synchronous extraction pipeline for a PDF document.
    Returns current fields immediately after extraction completes.
    Only valid for application/pdf documents in 'uploaded' or 'failed' status.
    """
    doc = get_object_or_404(Document, pk=doc_id, firm=request.user.firm)
    if doc.mime_type != "application/pdf":
        return Response(
            {"detail": "extraction only supported for PDF documents"},
            status=status.HTTP_400_BAD_REQUEST,
        )
    if doc.status not in ("uploaded", "failed"):
        return Response(
            {"detail": f"document already in status={doc.status}; re-extraction not allowed"},
            status=status.HTTP_409_CONFLICT,
        )

    try:
        from documents.tasks_sync import run_extraction_for_document
        result = run_extraction_for_document(doc)
    except Exception as e:
        import logging
        logging.getLogger(__name__).error("Extraction failed for %s: %s", doc_id, type(e).__name__)
        return Response(
            {"detail": "extraction failed", "error": type(e).__name__},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    doc.refresh_from_db()
    audit(
        firm=request.user.firm,
        actor=request.user,
        action="extract",
        target_type="document",
        target_id=str(doc.id),
        context={"form_kind": doc.form_kind, "field_count": len(result.fields)},
    )
    return Response(
        {
            "id": str(doc.id),
            "status": doc.status,
            "field_count": len(result.fields),
            "ocr_empty": result.ocr_empty,
        },
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def review_field(request: Request, doc_id: str, field_id: str) -> Response:
    """
    action: "accept" | "edit" | "reject"
    value:  required if action == "edit"; ignored otherwise
    """
    field = get_object_or_404(ExtractedField, pk=field_id, document_id=doc_id)
    action = request.data.get("action", "")
    if action not in ("accept", "edit", "reject"):
        return Response({"detail": "invalid action"}, status=status.HTTP_400_BAD_REQUEST)

    if action == "edit":
        new_value = request.data.get("value", "")
        field.edited_value_text = str(new_value)
        field.review_status = "edited"
    elif action == "accept":
        field.review_status = "accepted"
    else:
        field.review_status = "rejected"

    field.edited_by = request.user
    field.edited_at = timezone.now()
    field.save(
        update_fields=["review_status", "edited_value_text", "edited_by", "edited_at"]
    )

    audit(
        firm=request.user.firm,
        actor=request.user,
        action="update",
        target_type="extracted_field",
        target_id=str(field.id),
        # Never log the field's value — just the decision.
        context={"action": action, "key": field.key},
    )
    return Response({"id": str(field.id), "review_status": field.review_status})
