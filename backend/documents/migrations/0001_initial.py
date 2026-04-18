import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("core", "0002_runtime_role"),
        ("clients", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Document",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("tax_year", models.PositiveSmallIntegerField()),
                (
                    "form_kind",
                    models.CharField(
                        choices=[
                            ("w2", "W-2"),
                            ("1099_nec", "1099-NEC"),
                            ("1099_int", "1099-INT"),
                            ("1099_div", "1099-DIV"),
                            ("1099_b", "1099-B"),
                            ("1099_r", "1099-R"),
                            ("1098", "1098"),
                            ("k1", "K-1"),
                            ("statement", "Bank/Brokerage Statement"),
                            ("unknown", "Unknown"),
                        ],
                        default="unknown",
                        max_length=16,
                    ),
                ),
                ("storage_key", models.CharField(max_length=256)),
                ("sha256", models.CharField(db_index=True, max_length=64)),
                ("size_bytes", models.PositiveBigIntegerField()),
                ("mime_type", models.CharField(max_length=64)),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("uploaded", "uploaded"),
                            ("extracting", "extracting"),
                            ("extracted", "extracted"),
                            ("review_ready", "review_ready"),
                            ("reviewed", "reviewed"),
                            ("failed", "failed"),
                        ],
                        default="uploaded",
                        max_length=16,
                    ),
                ),
                ("uploaded_at", models.DateTimeField(auto_now_add=True)),
                ("extracted_at", models.DateTimeField(blank=True, null=True)),
                ("failure_reason", models.CharField(blank=True, default="", max_length=128)),
                (
                    "client",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="documents",
                        to="clients.client",
                    ),
                ),
                (
                    "firm",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, related_name="+", to="core.firm"
                    ),
                ),
            ],
            options={"db_table": "document"},
        ),
        migrations.AddConstraint(
            model_name="document",
            constraint=models.UniqueConstraint(
                fields=("firm", "client", "tax_year", "sha256"), name="doc_dedup_uq"
            ),
        ),
        migrations.AddIndex(
            model_name="document",
            index=models.Index(fields=["firm", "client", "tax_year"], name="doc_firm_client_year_idx"),
        ),
        migrations.AddIndex(
            model_name="document",
            index=models.Index(fields=["firm", "status"], name="doc_firm_status_idx"),
        ),
        migrations.CreateModel(
            name="ExtractedField",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("key", models.CharField(max_length=64)),
                ("value_text", models.TextField()),
                ("value_minor_units", models.BigIntegerField(blank=True, null=True)),
                ("currency", models.CharField(default="USD", max_length=3)),
                ("confidence", models.FloatField()),
                ("source_page", models.PositiveIntegerField(blank=True, null=True)),
                ("source_bbox", models.JSONField(blank=True, null=True)),
                (
                    "review_status",
                    models.CharField(
                        choices=[
                            ("pending", "pending"),
                            ("accepted", "accepted"),
                            ("edited", "edited"),
                            ("rejected", "rejected"),
                        ],
                        default="pending",
                        max_length=16,
                    ),
                ),
                ("edited_value_text", models.TextField(blank=True, default="")),
                ("edited_at", models.DateTimeField(blank=True, null=True)),
                (
                    "document",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="fields",
                        to="documents.document",
                    ),
                ),
                (
                    "edited_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "firm",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, related_name="+", to="core.firm"
                    ),
                ),
            ],
            options={"db_table": "extracted_field"},
        ),
        migrations.AddConstraint(
            model_name="extractedfield",
            constraint=models.UniqueConstraint(fields=("document", "key"), name="ef_doc_key_uq"),
        ),
        migrations.AddIndex(
            model_name="extractedfield",
            index=models.Index(fields=["firm", "document"], name="ef_firm_doc_idx"),
        ),
        migrations.CreateModel(
            name="Flag",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                (
                    "reason",
                    models.CharField(
                        choices=[
                            ("low_confidence", "low_confidence"),
                            ("range_anomaly", "range_anomaly"),
                            ("id_mismatch", "id_mismatch"),
                            ("duplicate", "duplicate"),
                            ("missing_dependency", "missing_dependency"),
                            ("cross_field_mismatch", "cross_field_mismatch"),
                        ],
                        max_length=32,
                    ),
                ),
                (
                    "severity",
                    models.CharField(
                        choices=[("info", "info"), ("warn", "warn"), ("block", "block")],
                        default="warn",
                        max_length=8,
                    ),
                ),
                ("message", models.CharField(max_length=256)),
                ("resolved", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "client",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="flags",
                        to="clients.client",
                    ),
                ),
                (
                    "document",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="flags",
                        to="documents.document",
                    ),
                ),
                (
                    "field",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="flags",
                        to="documents.extractedfield",
                    ),
                ),
                (
                    "firm",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, related_name="+", to="core.firm"
                    ),
                ),
            ],
            options={"db_table": "flag"},
        ),
        migrations.AddIndex(
            model_name="flag",
            index=models.Index(fields=["firm", "client", "resolved"], name="flag_firm_client_res_idx"),
        ),
        migrations.AddIndex(
            model_name="flag",
            index=models.Index(fields=["firm", "reason"], name="flag_firm_reason_idx"),
        ),
        # RLS policies on every new tenant table.
        migrations.RunSQL(
            sql=[
                "ALTER TABLE document ENABLE ROW LEVEL SECURITY;",
                "ALTER TABLE document FORCE ROW LEVEL SECURITY;",
                (
                    "CREATE POLICY document_firm_isolation ON document "
                    "USING (firm_id::text = current_setting('app.current_firm_id', true)) "
                    "WITH CHECK (firm_id::text = current_setting('app.current_firm_id', true));"
                ),
                "ALTER TABLE extracted_field ENABLE ROW LEVEL SECURITY;",
                "ALTER TABLE extracted_field FORCE ROW LEVEL SECURITY;",
                (
                    "CREATE POLICY ef_firm_isolation ON extracted_field "
                    "USING (firm_id::text = current_setting('app.current_firm_id', true)) "
                    "WITH CHECK (firm_id::text = current_setting('app.current_firm_id', true));"
                ),
                "ALTER TABLE flag ENABLE ROW LEVEL SECURITY;",
                "ALTER TABLE flag FORCE ROW LEVEL SECURITY;",
                (
                    "CREATE POLICY flag_firm_isolation ON flag "
                    "USING (firm_id::text = current_setting('app.current_firm_id', true)) "
                    "WITH CHECK (firm_id::text = current_setting('app.current_firm_id', true));"
                ),
            ],
            reverse_sql=[
                "DROP POLICY IF EXISTS flag_firm_isolation ON flag;",
                "ALTER TABLE flag DISABLE ROW LEVEL SECURITY;",
                "DROP POLICY IF EXISTS ef_firm_isolation ON extracted_field;",
                "ALTER TABLE extracted_field DISABLE ROW LEVEL SECURITY;",
                "DROP POLICY IF EXISTS document_firm_isolation ON document;",
                "ALTER TABLE document DISABLE ROW LEVEL SECURITY;",
            ],
        ),
    ]
