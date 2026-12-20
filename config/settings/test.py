"""Test settings: fast hashing, in-memory email, isolated cache key prefix."""

from .base import *  # noqa: F403
from .base import CACHES

DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
CACHES = {**CACHES, "default": {**CACHES["default"], "KEY_PREFIX": "cc-test"}}
COSMO_REQUIRE_STAFF_MFA = False
# A real key in .env must never reach tests: they fake the Claude client and set a key themselves.
ANTHROPIC_API_KEY = ""
