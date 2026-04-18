"""
Postmark email adapter for dependency reminder emails.

In dev (no POSTMARK_SERVER_TOKEN), falls back to Django's SMTP backend (Mailhog).
In prod, sends via the Postmark API with idempotency key support.
"""
from __future__ import annotations

from dataclasses import dataclass

from django.conf import settings
from django.core.mail import send_mail


@dataclass(frozen=True)
class EmailResult:
    """Result of sending an email via Postmark or dev SMTP."""
    success: bool
    message_id: str | None
    error: str | None


class PostmarkAdapter:
    """
    Adapter for outbound transactional email.

    Uses Postmark in production (POSTMARK_SERVER_TOKEN set).
    Falls back to Django's EMAIL_BACKEND (Mailhog in dev) when no token is set.
    """

    def __init__(self) -> None:
        self.server_token = settings.POSTMARK_SERVER_TOKEN
        self._dev_mode = not self.server_token

    def send_dependency_request(
        self,
        to_email: str,
        to_name: str,
        client_slug: str,
        dependency_kind: str,
        tax_year: int,
        due_date: str | None = None,
        idempotency_key: str | None = None,
    ) -> EmailResult:
        """Send a dependency request email to a client."""
        if self._dev_mode:
            return self._send_via_smtp(
                to_email=to_email,
                to_name=to_name,
                dependency_kind=dependency_kind,
                tax_year=tax_year,
                due_date=due_date,
                idempotency_key=idempotency_key,
            )
        return self._send_via_postmark(
            to_email=to_email,
            to_name=to_name,
            dependency_kind=dependency_kind,
            tax_year=tax_year,
            due_date=due_date,
            idempotency_key=idempotency_key,
        )

    def _send_via_smtp(
        self,
        to_email: str,
        to_name: str,
        dependency_kind: str,
        tax_year: int,
        due_date: str | None,
        idempotency_key: str | None = None,
    ) -> EmailResult:
        """Dev fallback: send via Django SMTP backend (Mailhog)."""
        try:
            formatted_kind = self._format_dependency_kind(dependency_kind)
            due_str = f" by {due_date}" if due_date else " as soon as possible"
            subject = f"Document Request: {formatted_kind} ({tax_year})"
            body = (
                f"Dear {to_name},\n\n"
                f"We are writing to request your {formatted_kind} for tax year {tax_year}. "
                f"Please provide this document{due_str}.\n\n"
                f"Thank you,\nYour CPA Team"
            )
            send_mail(
                subject=subject,
                message=body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[to_email],
                fail_silently=False,
            )
            return EmailResult(success=True, message_id=idempotency_key, error=None)
        except Exception as e:
            return EmailResult(success=False, message_id=None, error=str(e))

    def _send_via_postmark(
        self,
        to_email: str,
        to_name: str,
        dependency_kind: str,
        tax_year: int,
        due_date: str | None,
        idempotency_key: str | None,
    ) -> EmailResult:
        """Production: send via Postmark API."""
        try:
            import postmark
            client = postmark.PostmarkClient(server_token=self.server_token)
            template_model = {
                "client_name": to_name,
                "dependency_kind": self._format_dependency_kind(dependency_kind),
                "tax_year": str(tax_year),
                "due_date": due_date or "as soon as possible",
            }
            kwargs = dict(
                From=settings.DEFAULT_FROM_EMAIL,
                To=to_email,
                TemplateAlias="dependency-request",
                TemplateModel=template_model,
                MessageStream="outbound",
            )
            if idempotency_key:
                kwargs["IdempotencyKey"] = idempotency_key
            response = client.send_email_with_template(**kwargs)
            if response and len(response) > 0:
                return EmailResult(success=True, message_id=response[0]["MessageID"], error=None)
            return EmailResult(success=False, message_id=None, error="No response from Postmark")
        except Exception as e:
            return EmailResult(success=False, message_id=None, error=str(e))

    def _format_dependency_kind(self, kind: str) -> str:
        return kind.replace("_", " ").title()
