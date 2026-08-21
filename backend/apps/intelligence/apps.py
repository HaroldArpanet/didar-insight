import logging

from django.apps import AppConfig

logger = logging.getLogger("apps.intelligence")


class IntelligenceConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.intelligence"
    label = "intelligence"

    def ready(self):
        import os
        import sys

        if os.environ.get("DJANGO_SKIP_LLM_STARTUP_CHECK") == "1":
            return
        # Only run the live proxy check for long-running server processes, never for
        # one-shot management commands (migrate, makemigrations, test, seed, ...).
        is_server_process = "gunicorn" in sys.argv[0] or (len(sys.argv) > 1 and sys.argv[1] == "runserver")
        if not is_server_process:
            return
        try:
            from .client import startup_proxy_self_test

            startup_proxy_self_test()
        except Exception:
            logger.exception("LLM proxy self-test raised unexpectedly during startup")
