"""Base settings shared by every environment.

Environment-specific overrides live in dev.py / test.py / prod.py.
All secrets and deployment knobs come from environment variables (see .env.example).
"""

from pathlib import Path

import environ
from django.utils.csp import CSP
from django.utils.translation import gettext_lazy as _

BASE_DIR = Path(__file__).resolve().parents[2]
VAR_DIR = BASE_DIR / "var"

env = environ.Env()
if (BASE_DIR / ".env").exists():
    environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# ---------------------------------------------------------------------------
# Applications
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    # Admin theme + translated model fields must load before django.contrib.admin.
    "unfold",
    "unfold.contrib.filters",
    "unfold.contrib.forms",
    "modeltranslation",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.sites",
    "django.contrib.sitemaps",
    "django.contrib.postgres",
    "django_htmx",
    "allauth",
    "allauth.account",
    "allauth.mfa",
    # Cosmo Critica platform
    "cosmocritica.core",
    "cosmocritica.accounts",
    "cosmocritica.geo",
    "cosmocritica.activity",
    "cosmocritica.charts",
    "cosmocritica.legal",
    "cosmocritica.theming",
    "cosmocritica.kb",
    "cosmocritica.assistant",
    # Modules
    "cosmocritica.modules.humandesign",
    "cosmocritica.modules.astrology",
    "cosmocritica.modules.tarot",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    # Must sit *after* the CSP middleware so its process_response runs first.
    "cosmocritica.core.middleware.AdminCSPReportOnlyMiddleware",
    "allauth.account.middleware.AccountMiddleware",
    "cosmocritica.core.middleware.StaffMFAMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    # Needs request.user and request.htmx; sets the visitor cookie and logs page views.
    "cosmocritica.activity.middleware.VisitorMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"
SITE_ID = 1

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.template.context_processors.csp",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "cosmocritica.core.context_processors.site",
                "cosmocritica.theming.context_processors.theme",
            ],
        },
    },
]

# ---------------------------------------------------------------------------
# Data stores
# ---------------------------------------------------------------------------
DATABASES = {
    "default": env.db("DATABASE_URL", default="postgres://cosmo:cosmo@localhost:55432/cosmocritica"),
}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DATABASES["default"]["CONN_HEALTH_CHECKS"] = True
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("REDIS_URL", default="redis://localhost:56379/0"),
        "KEY_PREFIX": "cc",
        "TIMEOUT": 300,
    }
}
SESSION_ENGINE = "django.contrib.sessions.backends.cached_db"

# ---------------------------------------------------------------------------
# Auth (django-allauth, email-only login, custom user)
# ---------------------------------------------------------------------------
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "django.contrib.auth.backends.ModelBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*", "password1*", "password2*"]
ACCOUNT_USER_MODEL_USERNAME_FIELD = None
ACCOUNT_UNIQUE_EMAIL = True
ACCOUNT_EMAIL_VERIFICATION = "optional"
ACCOUNT_LOGOUT_ON_PASSWORD_CHANGE = False
ACCOUNT_SESSION_REMEMBER = True
ACCOUNT_FORMS = {
    "login": "cosmocritica.accounts.forms.LoginForm",
    "signup": "cosmocritica.accounts.forms.SignupForm",
}
LOGIN_URL = "account_login"
LOGIN_REDIRECT_URL = "accounts:panel"
ACCOUNT_LOGOUT_REDIRECT_URL = "core:home"
MFA_SUPPORTED_TYPES = ["totp", "recovery_codes"]
MFA_TOTP_ISSUER = "Cosmo Critica"
COSMO_REQUIRE_STAFF_MFA = env.bool("COSMO_REQUIRE_STAFF_MFA", default=True)

# ---------------------------------------------------------------------------
# Internationalisation — Turkish first, English-ready
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "tr"
LANGUAGES = [("tr", _("Türkçe"))]
MODELTRANSLATION_LANGUAGES = ("tr", "en")
MODELTRANSLATION_DEFAULT_LANGUAGE = "tr"
MODELTRANSLATION_FALLBACK_LANGUAGES = ("tr",)
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Europe/Istanbul"
USE_I18N = True
USE_TZ = True

# ---------------------------------------------------------------------------
# Static & media
# ---------------------------------------------------------------------------
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = VAR_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = VAR_DIR / "media"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


# ---------------------------------------------------------------------------
# Email
# ---------------------------------------------------------------------------
def _mailer_from_url(url_var: str, default: str) -> dict:
    """Translate an EMAIL_URL (smtp://user:pass@host:port, consolemail://) into a MAILERS entry."""
    cfg = env.email_url(url_var, default=default)
    options = {}
    if cfg["EMAIL_BACKEND"].endswith("smtp.EmailBackend"):
        options = {
            "host": cfg.get("EMAIL_HOST") or "localhost",
            "port": cfg.get("EMAIL_PORT") or 25,
            "username": cfg.get("EMAIL_HOST_USER") or "",
            "password": cfg.get("EMAIL_HOST_PASSWORD") or "",
            "use_tls": bool(cfg.get("EMAIL_USE_TLS")),
            "use_ssl": bool(cfg.get("EMAIL_USE_SSL")),
            "timeout": 10,
        }
    return {"BACKEND": cfg["EMAIL_BACKEND"], "OPTIONS": options}


MAILERS = {"default": _mailer_from_url("EMAIL_URL", "consolemail://")}
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Cosmo Critica <no-reply@cosmocritica.local>")
SERVER_EMAIL = DEFAULT_FROM_EMAIL

# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
ADMIN_URL_PREFIX = "yonetim/"

UNFOLD = {
    "SITE_TITLE": "Cosmo Critica Yönetim",
    "SITE_HEADER": "Cosmo Critica",
    "DASHBOARD_CALLBACK": "cosmocritica.core.admin_dashboard.dashboard_callback",
    # Active theme variables + bodygraph styles (the mini bodygraph on the person page).
    "STYLES": [
        "cosmocritica.core.admin_dashboard.theme_css_url",
        "cosmocritica.core.admin_dashboard.admin_css_url",
    ],
}
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, CSP.NONCE],
    "style-src": [CSP.SELF],
    "img-src": [CSP.SELF, "data:"],
    "font-src": [CSP.SELF],
    "connect-src": [CSP.SELF],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
CSRF_COOKIE_HTTPONLY = True  # JS reads the token from the form's hidden input, never the cookie
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"

# ---------------------------------------------------------------------------
# Cosmo Critica platform settings
# ---------------------------------------------------------------------------
COSMO_SITE_NAME = "Cosmo Critica"
# Public host name, used where no request is at hand (e-mails sent by allauth, sitemaps).
COSMO_SITE_DOMAIN = env("COSMO_SITE_DOMAIN", default="localhost:8000")
TRUSTED_PROXY_COUNT = env.int("TRUSTED_PROXY_COUNT", default=0)
COSMO_EPHEMERIS_DIR = VAR_DIR / "ephemeris"
COSMO_GEONAMES_DIR = VAR_DIR / "geonames"

# Access policy chain (cosmocritica.core.policy). Quotas/plans slot in here later.
COSMO_ACCESS_POLICY = [
    "cosmocritica.core.policy.BlockPolicy",
    "cosmocritica.core.policy.RateLimitPolicy",
    "cosmocritica.core.policy.QuotaPolicy",
]
# Abuse limits per action, applied per IP and per visitor/account. Staff are exempt.
COSMO_RATE_LIMITS = {
    "chart.create": ("20/h", "100/d"),
    "kb.search": ("60/m",),
    "account.export": ("5/h",),
    "account.delete": ("10/h",),  # password attempts on the delete-account form
    "person.edit": ("60/h",),  # every edit recomputes the person's results
    "tarot.ai": ("10/h", "30/d"),  # each AI summary is a paid API call
    "rectify.start": ("20/h", "60/d"),  # a "find my rising sign" session
    "rectify.step": ("600/h",),  # every answer re-scores a whole day of slices
    "rectify.ai": ("20/h", "60/d"),  # each story reading or explanation is a paid API call
}
# Retention in days, used by prune_activity / purge_unclaimed / purge_deleted (run them daily).
# Keep in step with the privacy notice ("Saklama süreleri"); legal review pending.
COSMO_RETENTION_DAYS = {
    "activity": env.int("COSMO_RETENTION_ACTIVITY_DAYS", default=730),  # logs and stale visitors
    "unclaimed": env.int("COSMO_RETENTION_UNCLAIMED_DAYS", default=365),  # anonymous charts after last visit
    "deleted": env.int("COSMO_RETENTION_DELETED_DAYS", default=30),  # soft-deleted people and charts
}
COSMO_ANTIBOT_MIN_SECONDS = env.float("COSMO_ANTIBOT_MIN_SECONDS", default=2.0)

# Tarot AI summary (Claude). Shown only when ANTHROPIC_API_KEY is set and the AI consent
# text (legal: ai_processing) exists. Prices are USD per million tokens, for the admin's
# cost estimate; keep them in step with the model.
ANTHROPIC_API_KEY = env("ANTHROPIC_API_KEY", default="")
COSMO_TAROT_AI = {
    "enabled": env.bool("COSMO_TAROT_AI_ENABLED", default=True),
    "model": env("COSMO_TAROT_AI_MODEL", default="claude-opus-5-5"),
    "effort": env("COSMO_TAROT_AI_EFFORT", default="low"),
    "max_tokens": env.int("COSMO_TAROT_AI_MAX_TOKENS", default=4000),
    "timeout": env.float("COSMO_TAROT_AI_TIMEOUT", default=60.0),
    # Server-side retry on another model when the requested one declines (refusal).
    "fallbacks": env.bool("COSMO_TAROT_AI_FALLBACKS", default=True),
    # Summaries per day for the whole site; the button hides when it is reached.
    "daily_cap": env.int("COSMO_TAROT_AI_DAILY_CAP", default=300),
    "prices": {"input": 4.0, "output": 20.0, "cache_write": 5.0, "cache_read": 0.2},
}

# Private AI assistant (Claude) for Human Design and astrology: the owner and accounts given the
# "assistant.use_assistant" permission. Claude reads charts only through tools that run our own
# engines; the people it can see are the asking account's own. Shown only with ANTHROPIC_API_KEY.
COSMO_ASSISTANT = {
    "enabled": env.bool("COSMO_ASSISTANT_ENABLED", default=True),
    # Chosen per conversation from "models"; this one is preselected.
    "model": env("COSMO_ASSISTANT_MODEL", default="claude-sonnet-5-5"),
    # USD per million tokens; cache_write is the five-minute cache (1.25 × input).
    "models": {
        "claude-opus-5-5": {
            "label": "Claude Opus 5.5",
            "prices": {"input": 4.0, "output": 20.0, "cache_write": 5.0, "cache_read": 0.2},
        },
        "claude-sonnet-5-5": {
            "label": "Claude Sonnet 5.5",
            "prices": {"input": 2.0, "output": 10.0, "cache_write": 2.5, "cache_read": 0.1},
        },
    },
    # Thinking depth per conversation: "standard" and "deep" (low … max on both models).
    "efforts": {
        "standard": env("COSMO_ASSISTANT_EFFORT", default="medium"),
        "deep": env("COSMO_ASSISTANT_DEEP_EFFORT", default="high"),
    },
    "max_tokens": env.int("COSMO_ASSISTANT_MAX_TOKENS", default=32000),
    # Seconds without data on the stream before the call fails (thinking can be quiet for a while).
    "timeout": env.float("COSMO_ASSISTANT_TIMEOUT", default=300.0),
    # Tool rounds per message; the next answer then has to come without tools.
    "max_rounds": env.int("COSMO_ASSISTANT_MAX_ROUNDS", default=8),
    "fallbacks": env.bool("COSMO_ASSISTANT_FALLBACKS", default=True),
    # Messages per account per day (staff are exempt from COSMO_RATE_LIMITS, so this is the guard).
    "daily_messages": env.int("COSMO_ASSISTANT_DAILY_MESSAGES", default=100),
    "max_message_chars": 6000,
}

# Claude in the rising-sign finder: reads a free-text birth story into proposed anchors (the
# person confirms each) and explains the result from the engine's numbers. "staff" is the owner
# and accounts given "astrology.use_rectify_ai"; "public" opens it to every visitor. Either way
# the person consents once per session (legal: ai_rectify). Shown only with ANTHROPIC_API_KEY.
COSMO_RECTIFY_AI = {
    "enabled": env.bool("COSMO_RECTIFY_AI_ENABLED", default=True),
    "audience": env("COSMO_RECTIFY_AI_AUDIENCE", default="staff"),
    "model": env("COSMO_RECTIFY_AI_MODEL", default="claude-opus-5-5"),
    "effort": env("COSMO_RECTIFY_AI_EFFORT", default="low"),
    "max_tokens": env.int("COSMO_RECTIFY_AI_MAX_TOKENS", default=4000),
    "timeout": env.float("COSMO_RECTIFY_AI_TIMEOUT", default=60.0),
    "fallbacks": env.bool("COSMO_RECTIFY_AI_FALLBACKS", default=True),
    # Calls per day for the whole site (staff are exempt from COSMO_RATE_LIMITS).
    "daily_cap": env.int("COSMO_RECTIFY_AI_DAILY_CAP", default=300),
    # Story readings per session; an explanation is written once per result.
    "story_reads": 5,
    "max_story_chars": 1500,
    "prices": {"input": 4.0, "output": 20.0, "cache_write": 5.0, "cache_read": 0.2},
}

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "{levelname} {asctime} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "cosmocritica": {"level": env("COSMO_LOG_LEVEL", default="INFO")},
    },
}
