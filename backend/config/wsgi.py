import os
import sys

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()


def _refuse_unsafe_database_role() -> None:
    """In shared environments the app must not run as an owner/superuser/BYPASSRLS role."""
    from django.conf import settings
    from django.db import connection

    from ipa.core.grants import verify_runtime_role

    if not settings.ENV.is_shared_environment:
        return
    problems = verify_runtime_role()
    connection.close()
    if problems:
        sys.stderr.write("Refusing to start: " + "; ".join(problems) + "\n")
        raise SystemExit(3)


_refuse_unsafe_database_role()
