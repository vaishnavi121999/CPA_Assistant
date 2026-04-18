"""
Create a non-superuser runtime role so RLS is actually enforced.

Django connects as the owner/migration role (cpa_app), but wraps each
request / query in SET ROLE cpa_app_rt. cpa_app_rt has NOSUPERUSER and
NOBYPASSRLS, so FORCE ROW LEVEL SECURITY applies. Prod uses two fully
separate roles; dev collapses them at the connection level but still
enforces RLS via SET ROLE.
"""
from django.db import migrations


SETUP_SQL = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cpa_app_rt') THEN
        CREATE ROLE cpa_app_rt NOLOGIN NOSUPERUSER NOBYPASSRLS;
    END IF;
END
$$;

GRANT cpa_app_rt TO CURRENT_USER;

GRANT USAGE ON SCHEMA public TO cpa_app_rt;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO cpa_app_rt;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO cpa_app_rt;

ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO cpa_app_rt;
ALTER DEFAULT PRIVILEGES FOR ROLE CURRENT_USER IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO cpa_app_rt;

-- Append-only enforcement applies to the runtime role too.
REVOKE UPDATE, DELETE ON audit_log FROM cpa_app_rt;
"""

TEARDOWN_SQL = """
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM cpa_app_rt;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM cpa_app_rt;
REVOKE ALL ON SCHEMA public FROM cpa_app_rt;
"""


class Migration(migrations.Migration):

    dependencies = [("core", "0001_initial")]

    operations = [migrations.RunSQL(sql=SETUP_SQL, reverse_sql=TEARDOWN_SQL)]
