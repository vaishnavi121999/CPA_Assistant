import os
import json
import uuid
import logging
import threading
from datetime import datetime, timedelta

from apscheduler.schedulers.background import BackgroundScheduler

logger = logging.getLogger(__name__)

_HERE = os.path.dirname(os.path.abspath(__file__))
_FDE_ROOT = os.path.dirname(_HERE)

STORE_DIR = os.path.join(_FDE_ROOT, "store")
REMINDERS_FILE = os.path.join(STORE_DIR, "reminders.json")
CRON_SCHEDULES_FILE = os.path.join(STORE_DIR, "cron_schedules.json")

_scheduler: BackgroundScheduler = None
_reminders_lock = threading.Lock()
_cron_lock = threading.Lock()


def get_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = BackgroundScheduler(timezone="UTC")
        _scheduler.start()
        logger.info("[ReminderEngine] APScheduler started.")
    return _scheduler


# ── File helpers ──────────────────────────────────────────────────────────────

def _ensure_store():
    os.makedirs(STORE_DIR, exist_ok=True)
    for path in [REMINDERS_FILE, CRON_SCHEDULES_FILE]:
        if not os.path.exists(path):
            with open(path, "w") as f:
                json.dump([], f)


def _load_file(path: str) -> list:
    _ensure_store()
    try:
        with open(path) as f:
            return json.load(f)
    except (json.JSONDecodeError, ValueError):
        logger.warning("[ReminderEngine] Corrupt JSON in %s — resetting to []", path)
        with open(path, "w") as f:
            json.dump([], f)
        return []


def _save_file(path: str, data: list):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, default=str)
    os.replace(tmp, path)


# ── One-time reminders ────────────────────────────────────────────────────────

def create_one_time_reminder(
    client_id: str,
    dep_id: str,
    document_type: str,
    due_date: str = None,
    channel: str = "email",
) -> dict:
    """
    Idempotent: create a one-time pending reminder for a dependency.
    Deduplicates on (client_id, dep_id, reminder_type=one_time).
    """
    with _reminders_lock:
        reminders = _load_file(REMINDERS_FILE)
        existing = next(
            (r for r in reminders
             if r["client_id"] == client_id
             and r["dep_id"] == dep_id
             and r["reminder_type"] == "one_time"),
            None,
        )
        if existing:
            return {"reminder_id": existing["reminder_id"], "status": "already_exists"}

        reminder = {
            "reminder_id": f"REM-{uuid.uuid4().hex[:8].upper()}",
            "client_id": client_id,
            "dep_id": dep_id,
            "document_type": document_type,
            "reminder_type": "one_time",
            "channel": channel,
            "scheduled_for": due_date,
            "status": "pending",
            "created_at": datetime.utcnow().isoformat(),
            "sent_at": None,
        }
        reminders.append(reminder)
        _save_file(REMINDERS_FILE, reminders)

    # Schedule a one-shot APScheduler job to fire at due_date (or in 24h if no date given)
    if due_date:
        try:
            fire_at = datetime.fromisoformat(due_date.replace("Z", "+00:00")).replace(tzinfo=None)
        except (ValueError, AttributeError):
            fire_at = datetime.utcnow() + timedelta(hours=24)
    else:
        fire_at = datetime.utcnow() + timedelta(hours=24)

    if fire_at > datetime.utcnow():
        from pipeline.email_engine import send_reminder_email
        rid = reminder["reminder_id"]
        scheduler = get_scheduler()
        scheduler.add_job(
            func=lambda: (send_reminder_email(client_id, dep_id, document_type), mark_reminder_sent(rid)),
            trigger="date",
            run_date=fire_at,
            id=rid,
            replace_existing=True,
            misfire_grace_time=3600,
        )

    return {"reminder_id": reminder["reminder_id"], "status": "created"}


def mark_reminder_sent(reminder_id: str):
    with _reminders_lock:
        reminders = _load_file(REMINDERS_FILE)
        for r in reminders:
            if r["reminder_id"] == reminder_id:
                r["status"] = "sent"
                r["sent_at"] = datetime.utcnow().isoformat()
                break
        _save_file(REMINDERS_FILE, reminders)


# ── Cron / recurring reminders ────────────────────────────────────────────────

def set_cron_reminder(
    client_id: str,
    dep_id: str,
    document_type: str,
    frequency_days: int,
    hour: int = 9,
    minute: int = 0,
) -> dict:
    """
    Upsert a cron-style recurring reminder for a dependency.
    Replaces any existing schedule for the same dep_id.
    Registers the job with APScheduler for the current process lifetime.
    Persists the schedule to disk so it survives restarts via load_all_cron_schedules().
    """
    with _cron_lock:
        schedules = _load_file(CRON_SCHEDULES_FILE)
        schedules = [s for s in schedules if s["dep_id"] != dep_id]

        next_fire = (datetime.utcnow() + timedelta(days=frequency_days)).isoformat()
        schedule = {
            "schedule_id": f"SCH-{uuid.uuid4().hex[:8].upper()}",
            "client_id": client_id,
            "dep_id": dep_id,
            "document_type": document_type,
            "frequency_days": frequency_days,
            "send_at_hour_utc": hour,
            "send_at_minute": minute,
            "active": True,
            "created_at": datetime.utcnow().isoformat(),
            "last_fired_at": None,
            "next_fire_at": next_fire,
        }
        schedules.append(schedule)
        _save_file(CRON_SCHEDULES_FILE, schedules)

    _register_with_scheduler(schedule)

    return {
        "schedule_id": schedule["schedule_id"],
        "status": "scheduled",
        "frequency_days": frequency_days,
        "next_fire_at": next_fire,
    }


def cancel_cron_reminder(dep_id: str) -> dict:
    schedules = _load_file(CRON_SCHEDULES_FILE)
    target = next((s for s in schedules if s["dep_id"] == dep_id), None)
    if not target:
        return {"error": f"No cron schedule found for dep_id={dep_id}"}

    target["active"] = False
    _save_file(CRON_SCHEDULES_FILE, schedules)

    scheduler = get_scheduler()
    job = scheduler.get_job(target["schedule_id"])
    if job:
        job.remove()

    return {"schedule_id": target["schedule_id"], "status": "cancelled"}


def _register_with_scheduler(schedule: dict):
    """Register a single cron schedule with the in-process APScheduler."""
    from pipeline.email_engine import send_reminder_email

    scheduler = get_scheduler()
    job_id = schedule["schedule_id"]

    existing = scheduler.get_job(job_id)
    if existing:
        existing.remove()

    scheduler.add_job(
        func=send_reminder_email,
        trigger="interval",
        days=schedule["frequency_days"],
        id=job_id,
        kwargs={
            "client_id": schedule["client_id"],
            "dep_id": schedule["dep_id"],
            "document_type": schedule["document_type"],
        },
        replace_existing=True,
    )
    logger.info(
        f"[ReminderEngine] Registered cron job {job_id} "
        f"every {schedule['frequency_days']}d for dep_id={schedule['dep_id']}"
    )


def load_all_cron_schedules():
    """
    Call once on app startup. Re-registers all active cron schedules with
    APScheduler so they survive a server restart.
    """
    schedules = _load_file(CRON_SCHEDULES_FILE)
    active = [s for s in schedules if s.get("active")]
    for s in active:
        _register_with_scheduler(s)
    logger.info(f"[ReminderEngine] Restored {len(active)} active cron schedules on startup.")


# ── Query helpers ─────────────────────────────────────────────────────────────

def get_client_reminders(client_id: str) -> dict:
    reminders = _load_file(REMINDERS_FILE)
    schedules = _load_file(CRON_SCHEDULES_FILE)
    return {
        "client_id": client_id,
        "one_time": [r for r in reminders if r["client_id"] == client_id],
        "recurring": [s for s in schedules if s["client_id"] == client_id and s.get("active")],
    }


def get_all_pending_reminders() -> list:
    reminders = _load_file(REMINDERS_FILE)
    return [r for r in reminders if r["status"] == "pending"]
