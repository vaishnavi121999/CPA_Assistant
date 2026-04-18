import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("core", "0002_runtime_role"),
    ]

    operations = [
        migrations.CreateModel(
            name="Client",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("slug", models.CharField(max_length=32)),
                ("name_ct", models.BinaryField()),
                ("email_ct", models.BinaryField(blank=True, null=True)),
                ("tin_ct", models.BinaryField(blank=True, null=True)),
                (
                    "entity_type",
                    models.CharField(
                        choices=[("individual", "individual"), ("business", "business")],
                        default="individual",
                        max_length=16,
                    ),
                ),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "firm",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT, related_name="+", to="core.firm"
                    ),
                ),
            ],
            options={"db_table": "client"},
        ),
        migrations.AddConstraint(
            model_name="client",
            constraint=models.UniqueConstraint(fields=("firm", "slug"), name="client_firm_slug_uq"),
        ),
        migrations.AddIndex(
            model_name="client",
            index=models.Index(fields=["firm", "created_at"], name="client_firm_ts_idx"),
        ),
        migrations.CreateModel(
            name="PriorReturnForm",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("tax_year", models.PositiveSmallIntegerField()),
                ("form_kind", models.CharField(max_length=32)),
                ("issuer_ref_hash", models.CharField(db_index=True, max_length=64)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "client",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="prior_forms",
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
            options={"db_table": "prior_return_form"},
        ),
        migrations.AddIndex(
            model_name="priorreturnform",
            index=models.Index(fields=["firm", "client", "tax_year"], name="prf_firm_client_year_idx"),
        ),
        migrations.AddIndex(
            model_name="priorreturnform",
            index=models.Index(fields=["firm", "client", "form_kind"], name="prf_firm_client_kind_idx"),
        ),
        # RLS policies on both tables.
        migrations.RunSQL(
            sql=[
                "ALTER TABLE client ENABLE ROW LEVEL SECURITY;",
                "ALTER TABLE client FORCE ROW LEVEL SECURITY;",
                (
                    "CREATE POLICY client_firm_isolation ON client "
                    "USING (firm_id::text = current_setting('app.current_firm_id', true)) "
                    "WITH CHECK (firm_id::text = current_setting('app.current_firm_id', true));"
                ),
                "ALTER TABLE prior_return_form ENABLE ROW LEVEL SECURITY;",
                "ALTER TABLE prior_return_form FORCE ROW LEVEL SECURITY;",
                (
                    "CREATE POLICY prf_firm_isolation ON prior_return_form "
                    "USING (firm_id::text = current_setting('app.current_firm_id', true)) "
                    "WITH CHECK (firm_id::text = current_setting('app.current_firm_id', true));"
                ),
            ],
            reverse_sql=[
                "DROP POLICY IF EXISTS prf_firm_isolation ON prior_return_form;",
                "ALTER TABLE prior_return_form DISABLE ROW LEVEL SECURITY;",
                "DROP POLICY IF EXISTS client_firm_isolation ON client;",
                "ALTER TABLE client DISABLE ROW LEVEL SECURITY;",
            ],
        ),
    ]
