import os
import json
import logging
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)

_HERE = os.path.dirname(os.path.abspath(__file__))
_FDE_ROOT = os.path.dirname(_HERE)
_REPO_ROOT = os.path.dirname(_FDE_ROOT)

STORE_DIR = os.path.join(_FDE_ROOT, "store")
DATA_DIR = os.path.join(_REPO_ROOT, "mock_data", "cpa_demo_data")
AUDIT_LOG_FILE = os.path.join(STORE_DIR, "email_audit_log.json")


def _load_data(filename: str):
    path = os.path.join(DATA_DIR, filename)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return []


def _append_audit(entry: dict):
    """Append-only audit log. Never writes PII — only opaque IDs and metadata."""
    os.makedirs(STORE_DIR, exist_ok=True)
    log = []
    if os.path.exists(AUDIT_LOG_FILE):
        with open(AUDIT_LOG_FILE) as f:
            log = json.load(f)
    log.append({**entry, "logged_at": datetime.utcnow().isoformat()})
    with open(AUDIT_LOG_FILE, "w") as f:
        json.dump(log, f, indent=2, default=str)


def send_email(
    to_address: str,
    subject: str,
    body: str,
    client_id: str,
    dep_id: str = None,
) -> dict:
    """
    Send a plain-text email.

    If SMTP_HOST env var is not set, operates in dev-mode: logs to audit trail
    without sending. This is the default safe path so no accidental sends during
    development with real client addresses.

    Audit log records only: client_id (opaque), dep_id, recipient domain, and
    outcome — never the full address, subject text, or body (which may contain
    client name from the template).
    """
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER")
    smtp_pass = os.getenv("SMTP_PASSWORD")
    from_addr = os.getenv("SMTP_FROM_ADDRESS", "noreply@firm.local")

    # Log domain only, never the full address
    recipient_domain = to_address.split("@")[-1] if "@" in to_address else "unknown"

    audit = {
        "client_id": client_id,
        "dep_id": dep_id,
        "recipient_domain": recipient_domain,
        "status": None,
        "mode": None,
    }

    if not smtp_host:
        audit["status"] = "dev_mode_logged"
        audit["mode"] = "dry_run"
        _append_audit(audit)
        logger.info(
            "[EmailEngine] DEV MODE — no SMTP configured. "
            f"client_id={client_id} dep_id={dep_id} domain={recipient_domain}"
        )
        return {
            "status": "dev_mode",
            "client_id": client_id,
            "message": "SMTP_HOST not configured. Email logged to audit trail only.",
        }

    try:
        msg = MIMEMultipart()
        msg["From"] = from_addr
        msg["To"] = to_address
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(smtp_host, smtp_port) as server:
            server.ehlo()
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(from_addr, [to_address], msg.as_string())

        audit["status"] = "sent"
        audit["mode"] = "smtp"
        _append_audit(audit)
        return {"status": "sent", "client_id": client_id}

    except Exception as exc:
        audit["status"] = "failed"
        audit["mode"] = "smtp"
        _append_audit(audit)
        # Log exception type only — not the message, which may echo PII from the address
        logger.error(f"[EmailEngine] SMTP failure client_id={client_id}: {type(exc).__name__}")
        return {"status": "failed", "client_id": client_id, "error": type(exc).__name__}


def send_reminder_email(client_id: str, dep_id: str, document_type: str) -> dict:
    """
    Called by the cron scheduler. Looks up the client's contact info and sends
    a reminder for the specified outstanding document.
    Updates last_fired_at on the cron schedule after send.
    """
    clients = _load_data("clients.json")
    client = next((c for c in clients if c["client_id"] == client_id), None)

    if not client:
        logger.error(f"[EmailEngine] Client not found for cron reminder client_id={client_id}")
        return {"status": "failed", "error": "client_not_found"}

    to_address = client.get("email", "")
    if not to_address:
        logger.error(f"[EmailEngine] No email on file for client_id={client_id}")
        return {"status": "failed", "error": "no_email_on_file"}

    contact_name = client.get("primary_contact_name", "")
    firm_name = os.getenv("FIRM_NAME", "Henderson & Associates")

    subject = f"Reminder: {document_type} still needed for your tax filing"
    body = (
        f"Hi {contact_name},\n\n"
        f"This is a friendly reminder that we are still waiting on the following "
        f"document to complete your tax filing:\n\n"
        f"  \u2022 {document_type}\n\n"
        f"Please upload it to your secure client portal at your earliest convenience, "
        f"or reply to this email if you have any questions.\n\n"
        f"Thank you,\n{firm_name}"
    )

    result = send_email(
        to_address=to_address,
        subject=subject,
        body=body,
        client_id=client_id,
        dep_id=dep_id,
    )

    # Update last_fired_at on the matching cron schedule
    from pipeline.reminder_engine import _load_file, _save_file, CRON_SCHEDULES_FILE
    schedules = _load_file(CRON_SCHEDULES_FILE)
    for s in schedules:
        if s["dep_id"] == dep_id:
            s["last_fired_at"] = datetime.utcnow().isoformat()
            break
    _save_file(CRON_SCHEDULES_FILE, schedules)

    return result


def get_email_audit_log(client_id: str = None) -> list:
    """Return audit log entries, optionally filtered to a single client."""
    if not os.path.exists(AUDIT_LOG_FILE):
        return []
    with open(AUDIT_LOG_FILE) as f:
        log = json.load(f)
    if client_id:
        return [e for e in log if e.get("client_id") == client_id]
    return log
