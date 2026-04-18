"""
Celery configuration for CPA Assistant.

This module configures Celery for async task processing and scheduled tasks
via Celery Beat. Tasks are defined in individual app modules (e.g., dependencies.tasks).
"""
from __future__ import annotations

import os

from celery import Celery
from celery.schedules import crontab

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("cpa_assistant")

# Load task modules from all registered Django apps.
app.config_from_object("django.conf:settings", namespace="CELERY")

# Auto-discover tasks in all installed apps.
app.autodiscover_tasks()

# Configure scheduled tasks (Celery Beat)
app.conf.beat_schedule = {
    # Process reminder schedules every minute
    "process-reminder-schedules": {
        "task": "dependencies.tasks.process_reminder_schedules",
        "schedule": crontab(minute="*"),  # Every minute
    },
    # Fire pending reminders every 5 minutes
    "fire-pending-reminders": {
        "task": "dependencies.tasks.fire_pending_reminders",
        "schedule": crontab(minute="*/5"),  # Every 5 minutes
    },
}

app.conf.timezone = "UTC"


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    """Debug task for testing Celery connectivity."""
    print(f"Request: {self.request!r}")
