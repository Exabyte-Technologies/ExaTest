import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from .runner_credentials import execution_enabled

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.environ.get("DEBUG", "0") == "1"
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "Set SECRET_KEY; use DEBUG=1 only for local development."
        )
    SECRET_KEY = "local-development-only-exatest-not-for-production"
if not DEBUG and (len(SECRET_KEY) < 50 or SECRET_KEY.startswith("replace-")):
    raise ImproperlyConfigured(
        "Production SECRET_KEY must be a unique random secret of at least 50 characters."
    )
if not DEBUG and not os.environ.get("POSTGRES_HOST"):
    raise ImproperlyConfigured("Production requires PostgreSQL; set POSTGRES_HOST.")
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(
    ","
)
PUBLIC_ORIGIN = os.environ.get("PUBLIC_ORIGIN", "http://localhost:5173").rstrip("/")
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "exams",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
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
            ]
        },
    }
]
if os.environ.get("POSTGRES_HOST"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": os.environ["POSTGRES_HOST"],
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            "NAME": os.environ.get("POSTGRES_DB", "exatest"),
            "USER": os.environ.get("POSTGRES_USER", "exatest"),
            "PASSWORD": os.environ["POSTGRES_PASSWORD"],
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            "OPTIONS": {"timeout": 20, "transaction_mode": "IMMEDIATE"},
        }
    }
AUTH_USER_MODEL = "exams.Teacher"
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
CSRF_TRUSTED_ORIGINS = [PUBLIC_ORIGIN]
SECURE_SSL_REDIRECT = not DEBUG
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
EMAIL_BACKEND = os.environ.get(
    "EMAIL_BACKEND",
    (
        "django.core.mail.backends.console.EmailBackend"
        if DEBUG
        else "django.core.mail.backends.smtp.EmailBackend"
    ),
)
EMAIL_HOST = os.environ.get("SMTP_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("SMTP_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
EMAIL_USE_TLS = os.environ.get("SMTP_TLS", "1") == "1"
DEFAULT_FROM_EMAIL = os.environ.get("FROM_EMAIL", "ExaTest <noreply@example.com>")
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "exams.authentication.ExamSessionAuthentication"
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PARSER_CLASSES": [
        "exams.parsers.ObjectJSONParser",
        "rest_framework.parsers.FormParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_THROTTLE_CLASSES": ["exams.throttles.DatabaseThrottle"],
    "EXCEPTION_HANDLER": "exams.errors.exception_handler",
}
DATA_UPLOAD_MAX_MEMORY_SIZE = 8 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

TRUST_PROXY = os.environ.get("TRUST_PROXY", "0") == "1"

# Student files remain private and must pass the attempt/state checks on each API
# request. Operator ceilings cannot be raised by author-supplied question JSON.
ATTEMPT_ASSET_LIMIT = int(os.environ.get("ATTEMPT_ASSET_LIMIT_MB", "500")) * 1024 * 1024
FILE_RESPONSE_LIMIT_MB = max(1, min(25, int(os.environ.get("FILE_RESPONSE_LIMIT_MB", "25"))))
AUDIO_RESPONSE_LIMIT_MB = max(1, min(25, int(os.environ.get("AUDIO_RESPONSE_LIMIT_MB", "25"))))
VIDEO_RESPONSE_LIMIT_MB = max(1, min(100, int(os.environ.get("VIDEO_RESPONSE_LIMIT_MB", "100"))))
RECORDING_LIMIT_SECONDS = max(1, min(300, int(os.environ.get("RECORDING_LIMIT_SECONDS", "300"))))
AUTHOR_PDF_LIMIT = 25 * 1024 * 1024
UPLOAD_CHUNK_LIMIT = 1024 * 1024
CODE_RUNNER_ENABLED = execution_enabled(os.environ)
CODE_RUNNER_URL = os.environ.get("CODE_RUNNER_URL", "").rstrip("/")
CODE_RUNNER_TOKEN = os.environ.get("CODE_RUNNER_TOKEN", "") if CODE_RUNNER_ENABLED else ""
CODE_RUNNER_TOKEN_FILE = os.environ.get("CODE_RUNNER_TOKEN_FILE", "") if CODE_RUNNER_ENABLED else ""
CODE_RUNNER_LANGUAGES = os.environ.get("CODE_RUNNER_LANGUAGES", "")
CODE_RUNNER_MEMORY_KB = max(16000, min(512000, int(os.environ.get("CODE_RUNNER_MEMORY_KB", "512000"))))
