"""
Django settings for the Didar Insight backend.

Design notes (see docs/architecture/tenancy.md for the full writeup):
- Single Postgres database for the whole platform. Two connection aliases:
  `default` (didar_app, RLS-enforced) for all ordinary application traffic,
  and `platform` (didar_platform_admin, BYPASSRLS) used exclusively by the
  internal platform_admin support endpoint in apps.tenancy.
- AUTH_USER_MODEL is a custom user tied to exactly one Organization.
"""
from datetime import timedelta
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env()
env_file = BASE_DIR / ".env"
if env_file.exists():
    environ.Env.read_env(str(env_file))

SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-dev-key-change-me")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "django_filters",
    "corsheaders",
    "apps.core",
    "apps.tenancy",
    "apps.datapipeline",
    "apps.rules_engine",
    "apps.intelligence",
    "apps.analytics",
    "apps.assistant",
    "apps.integrations_stub",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Must run after AuthenticationMiddleware (needs request.user) and wraps
    # the rest of the stack in one DB transaction so `SET LOCAL
    # app.current_org_id` stays in scope for every query the view issues.
    "apps.tenancy.middleware.TenantScopeMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", default="didar_insight"),
        "USER": env("POSTGRES_APP_USER", default="didar_app"),
        "PASSWORD": env("POSTGRES_APP_PASSWORD", default=""),
        "HOST": env("POSTGRES_HOST", default="postgres"),
        "PORT": env("POSTGRES_PORT", default="5432"),
        "CONN_MAX_AGE": 0,
    },
    # BYPASSRLS role — internal platform_admin support path ONLY. Never used
    # by ordinary org-scoped viewsets/serializers/querysets.
    "platform": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", default="didar_insight"),
        "USER": env("POSTGRES_PLATFORM_ADMIN_USER", default="didar_platform_admin"),
        "PASSWORD": env("POSTGRES_PLATFORM_ADMIN_PASSWORD", default=""),
        "HOST": env("POSTGRES_HOST", default="postgres"),
        "PORT": env("POSTGRES_PORT", default="5432"),
        "CONN_MAX_AGE": 0,
    },
}

AUTH_USER_MODEL = "tenancy.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fa-ir"
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
        "rest_framework.authentication.TokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
}

CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS", default=["http://localhost:5173", "http://127.0.0.1:5173"]
)
CORS_ALLOW_CREDENTIALS = True

# ---- Celery ------------------------------------------------------------
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://redis:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://redis:6379/2")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TASK_TIME_LIMIT = 15 * 60
CELERY_TASK_SOFT_TIME_LIMIT = 12 * 60
CELERY_BEAT_SCHEDULE = {}

# ---- LLM orchestration (apps.intelligence) ------------------------------
LLM_RUNTIME_PROVIDER = env("LLM_RUNTIME_PROVIDER", default="deepseek")

ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", default="")
ANTHROPIC_MODEL = env("ANTHROPIC_MODEL", default="claude-sonnet-4-5")

DEEPSEEK_API_KEY = env("DEEPSEEK_API_KEY", default="")
DEEPSEEK_BASE_URL = env("DEEPSEEK_BASE_URL", default="https://api.deepseek.com/v1")
DEEPSEEK_MODEL = env("DEEPSEEK_MODEL", default="deepseek-chat")

OPENROUTER_API_KEY = env("OPENROUTER_API_KEY", default="")
OPENROUTER_BASE_URL = env("OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1")
OPENROUTER_MODEL = env("OPENROUTER_MODEL", default="deepseek/deepseek-chat")

LLM_SOCKS_PROXY_URL = env("LLM_SOCKS_PROXY_URL", default="")
LLM_PROXY_ENABLED = env.bool("LLM_PROXY_ENABLED", default=True)

SUPERSET_URL = env("SUPERSET_URL", default="http://superset:8088")
SUPERSET_ADMIN_USERNAME = env("SUPERSET_ADMIN_USERNAME", default="admin")
SUPERSET_ADMIN_PASSWORD = env("SUPERSET_ADMIN_PASSWORD", default="")

# ---- Pipeline / rule sandbox execution -----------------------------------
PIPELINE_SANDBOX_TIMEOUT_SECONDS = env.int("PIPELINE_SANDBOX_TIMEOUT_SECONDS", default=60)
PIPELINE_SANDBOX_MEMORY_LIMIT_MB = env.int("PIPELINE_SANDBOX_MEMORY_LIMIT_MB", default=512)
PIPELINE_MAX_REPAIR_ATTEMPTS = env.int("PIPELINE_MAX_REPAIR_ATTEMPTS", default=4)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {"format": "%(asctime)s [%(levelname)s] %(name)s: %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
    },
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "apps": {"handlers": ["console"], "level": "DEBUG" if DEBUG else "INFO", "propagate": False},
    },
}
