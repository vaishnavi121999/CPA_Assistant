from .base import *  # noqa: F401,F403
from .base import env

DEBUG = False

# Prod MUST use separate migration vs runtime DB roles so RLS cannot be bypassed.
# Migration role (privileged) runs manage.py migrate; app role (runtime) has
# RLS policies enforced and cannot disable them.
if env("POSTGRES_APP_ROLE") == env("POSTGRES_MIGRATE_ROLE"):
    raise RuntimeError(
        "POSTGRES_APP_ROLE must differ from POSTGRES_MIGRATE_ROLE in prod. "
        "Same-role deployments can bypass Row-Level Security."
    )

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Postmark for transactional mail in prod.
if not env("POSTMARK_SERVER_TOKEN"):
    raise RuntimeError("POSTMARK_SERVER_TOKEN required in prod")
