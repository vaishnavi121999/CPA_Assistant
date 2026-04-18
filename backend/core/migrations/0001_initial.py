import uuid

import django.contrib.auth.models
import django.contrib.auth.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.CreateModel(
            name="Firm",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("name", models.CharField(max_length=200)),
                ("retention_years", models.PositiveSmallIntegerField(default=7)),
                ("timezone", models.CharField(default="America/New_York", max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"db_table": "firm"},
        ),
        migrations.CreateModel(
            name="User",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("password", models.CharField(max_length=128, verbose_name="password")),
                ("last_login", models.DateTimeField(blank=True, null=True, verbose_name="last login")),
                (
                    "is_superuser",
                    models.BooleanField(
                        default=False,
                        help_text=(
                            "Designates that this user has all permissions without explicitly assigning them."
                        ),
                        verbose_name="superuser status",
                    ),
                ),
                (
                    "username",
                    models.CharField(
                        error_messages={"unique": "A user with that username already exists."},
                        help_text="Required. 150 characters or fewer.",
                        max_length=150,
                        unique=True,
                        validators=[django.contrib.auth.validators.UnicodeUsernameValidator()],
                        verbose_name="username",
                    ),
                ),
                ("first_name", models.CharField(blank=True, max_length=150, verbose_name="first name")),
                ("last_name", models.CharField(blank=True, max_length=150, verbose_name="last name")),
                ("email", models.EmailField(blank=True, max_length=254, verbose_name="email address")),
                (
                    "is_staff",
                    models.BooleanField(
                        default=False,
                        help_text="Designates whether the user can log into this admin site.",
                        verbose_name="staff status",
                    ),
                ),
                (
                    "is_active",
                    models.BooleanField(
                        default=True,
                        help_text="Designates whether this user should be treated as active.",
                        verbose_name="active",
                    ),
                ),
                (
                    "date_joined",
                    models.DateTimeField(default=django.utils.timezone.now, verbose_name="date joined"),
                ),
                (
                    "firm",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="users",
                        to="core.firm",
                    ),
                ),
                (
                    "groups",
                    models.ManyToManyField(
                        blank=True,
                        related_name="user_set",
                        related_query_name="user",
                        to="auth.group",
                        verbose_name="groups",
                    ),
                ),
                (
                    "user_permissions",
                    models.ManyToManyField(
                        blank=True,
                        related_name="user_set",
                        related_query_name="user",
                        to="auth.permission",
                        verbose_name="user permissions",
                    ),
                ),
            ],
            options={"db_table": "app_user"},
            managers=[("objects", django.contrib.auth.models.UserManager())],
        ),
        migrations.CreateModel(
            name="AuditLog",
            fields=[
                ("id", models.BigAutoField(primary_key=True, serialize=False)),
                ("occurred_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("action", models.CharField(max_length=32)),
                ("target_type", models.CharField(max_length=64)),
                ("target_id", models.CharField(max_length=64)),
                ("context", models.JSONField(default=dict)),
                (
                    "firm",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="core.firm",
                    ),
                ),
                (
                    "actor",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "db_table": "audit_log",
                "indexes": [
                    models.Index(fields=["firm", "occurred_at"], name="audit_firm_ts_idx"),
                    models.Index(fields=["target_type", "target_id"], name="audit_target_idx"),
                ],
            },
        ),
        # --- Row-Level Security ---
        # Policies key off app.current_firm_id set by TenantRLSMiddleware.
        # FORCE ROW LEVEL SECURITY so even table owners cannot bypass.
        migrations.RunSQL(
            sql=[
                "ALTER TABLE firm ENABLE ROW LEVEL SECURITY;",
                "ALTER TABLE firm FORCE ROW LEVEL SECURITY;",
                (
                    "CREATE POLICY firm_self_isolation ON firm "
                    "USING (id::text = current_setting('app.current_firm_id', true)) "
                    "WITH CHECK (id::text = current_setting('app.current_firm_id', true));"
                ),
                "ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;",
                "ALTER TABLE audit_log FORCE ROW LEVEL SECURITY;",
                (
                    "CREATE POLICY audit_firm_isolation ON audit_log "
                    "USING (firm_id::text = current_setting('app.current_firm_id', true)) "
                    "WITH CHECK (firm_id::text = current_setting('app.current_firm_id', true));"
                ),
                # Append-only: the app DB role cannot UPDATE or DELETE audit rows.
                # A privileged export role (created out-of-band) may read for retention review.
                "REVOKE UPDATE, DELETE ON audit_log FROM PUBLIC;",
            ],
            reverse_sql=[
                "DROP POLICY IF EXISTS audit_firm_isolation ON audit_log;",
                "ALTER TABLE audit_log DISABLE ROW LEVEL SECURITY;",
                "DROP POLICY IF EXISTS firm_self_isolation ON firm;",
                "ALTER TABLE firm DISABLE ROW LEVEL SECURITY;",
            ],
        ),
    ]
