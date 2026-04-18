from django.urls import include, path
from rest_framework.routers import DefaultRouter

from clients.views import ClientViewSet
from dependencies.views import (
    DependencyViewSet,
    ReminderScheduleViewSet,
    ReminderViewSet,
    TimeEntryViewSet,
)

from . import views
from reports.views import ReportDraftViewSet, ReportVersionViewSet, SkillsDocViewSet
from documents import urls as documents_urls

router = DefaultRouter(trailing_slash=False)
router.register(r"clients", ClientViewSet, basename="client")
router.register(r"dependencies", DependencyViewSet, basename="dependency")
router.register(r"reminders", ReminderViewSet, basename="reminder")
router.register(r"reminder-schedules", ReminderScheduleViewSet, basename="reminder-schedule")
router.register(r"time-entries", TimeEntryViewSet, basename="time-entry")

# M3: Reports
router.register(r"report-drafts", ReportDraftViewSet, basename="report-draft")
router.register(r"report-versions", ReportVersionViewSet, basename="report-version")
router.register(r"skills-docs", SkillsDocViewSet, basename="skills-doc")

urlpatterns = [
    path("", include(router.urls)),
    path("me", views.me, name="me"),
    path("auth/login", views.login_view, name="login"),
    path("auth/logout", views.logout_view, name="logout"),
    path("auth/totp/verify", views.verify_totp, name="totp_verify"),
    path("documents", include(documents_urls)),
]
