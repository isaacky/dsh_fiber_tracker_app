"""Django settings for the Fibre Build Tracker.

All environment-specific values come from environment variables so the same
code runs on a laptop (SQLite) and in production (PostgreSQL).
"""
import os
from datetime import timedelta
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env_list(name, default=""):
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-insecure-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
if not DEBUG and (SECRET_KEY.startswith("dev-insecure") or SECRET_KEY.startswith("change-me") or len(SECRET_KEY) < 40):
    raise RuntimeError("Set DJANGO_SECRET_KEY to a long random value (50+ characters) before running in production.")
# In development (DEBUG) accept any host so phones on the same Wi-Fi can reach the API.
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "*" if DEBUG else "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "http://localhost:5173")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # third party
    "rest_framework",
    "django_filters",
    "corsheaders",
    "simple_history",
    # project modules
    "accounts",
    "network",
    "fieldwork",
    "quality",
    "billing",
    "integrations",
    "dashboard",
    "attachments",
    "notifications",
    "maintenance",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# SQLite for local development; set DATABASE_URL=postgres://... in production.
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}", conn_max_age=600
    )
}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Africa/Nairobi"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": ("accounts.permissions.RoleAccess",),
    "DEFAULT_FILTER_BACKENDS": (
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ),
    "DEFAULT_PAGINATION_CLASS": "config.pagination.Pagination",
    "PAGE_SIZE": 50,
    "COERCE_DECIMAL_TO_STRING": False,
    "DEFAULT_THROTTLE_RATES": {"password": os.environ.get("PASSWORD_THROTTLE", "10/hour")},
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=8),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")

# SAP S/4HANA connection (optional). Leave SAP_BASE_URL empty to use CSV uploads only.
SAP = {
    "BASE_URL": os.environ.get("SAP_BASE_URL", ""),
    "USER": os.environ.get("SAP_USER", ""),
    "PASSWORD": os.environ.get("SAP_PASSWORD", ""),
    "CLIENT": os.environ.get("SAP_CLIENT", ""),
    "PLANT": os.environ.get("SAP_PLANT", ""),
    "TIMEOUT": int(os.environ.get("SAP_TIMEOUT", "30")),
}

# ---- Email (password reset). In development emails are printed in the runserver console.
# For production set EMAIL_HOST etc. (e.g. Office 365: smtp.office365.com, port 587, TLS).
EMAIL_BACKEND = os.environ.get(
    "EMAIL_BACKEND",
    "django.core.mail.backends.smtp.EmailBackend" if os.environ.get("EMAIL_HOST")
    else "django.core.mail.backends.console.EmailBackend",
)
EMAIL_HOST = os.environ.get("EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("EMAIL_USE_TLS", "1") == "1"
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "Fibre Build Tracker <no-reply@localhost>")
# Where the React app lives — used to build the link in reset emails.
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5173")

# ---- Mobile app
# The app refuses to sync if it is older than this (forces crews to update after breaking changes).
MOBILE_MIN_VERSION = os.environ.get("MOBILE_MIN_VERSION", "1.0.0")
DATA_UPLOAD_MAX_MEMORY_SIZE = 15 * 1024 * 1024
PASSWORD_RESET_TIMEOUT = int(os.environ.get("PASSWORD_RESET_TIMEOUT", str(24 * 3600)))


# ---------------------------------------------------------------- notifications (email + SMS)
# SMS_BACKEND: console (prints SMS in the terminal) | africastalking | disabled
SMS_BACKEND = os.environ.get("SMS_BACKEND", "console")
AT_USERNAME = os.environ.get("AT_USERNAME", "")          # Africa's Talking app username ("sandbox" for testing)
AT_API_KEY = os.environ.get("AT_API_KEY", "")
AT_SENDER_ID = os.environ.get("AT_SENDER_ID", "")        # approved alphanumeric sender ID, optional
AT_SANDBOX = os.environ.get("AT_SANDBOX", "0") == "1"
SMS_QUIET_HOURS = os.environ.get("SMS_QUIET_HOURS", "21:00-06:30")  # non-urgent SMS wait until morning; "" = off
NOTIFY_DIGEST_HOUR = int(os.environ.get("NOTIFY_DIGEST_HOUR", "17"))
NOTIFICATIONS_ASYNC = os.environ.get("NOTIFICATIONS_ASYNC", "1") == "1"  # send in a background thread


# ---------------------------------------------------------------- production (behind the HTTPS proxy)
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"
    # HSTS: browsers will refuse plain HTTP for this domain. Start small; raise to 31536000 once stable.
    SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", "3600"))
    X_FRAME_OPTIONS = "DENY"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
    "loggers": {"django.request": {"handlers": ["console"], "level": "WARNING", "propagate": False}},
}
