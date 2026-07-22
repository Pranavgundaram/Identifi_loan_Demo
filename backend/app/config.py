"""Pydantic-settings config object. Values load from environment / backend/.env."""

import secrets
import warnings
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent

# Only used if JWT_SECRET isn't set — regenerated every process start, which
# invalidates all existing login sessions on restart. Fine for local/dev use;
# a real deploy must set JWT_SECRET explicitly (see infra/README.md) or every
# redeploy logs everyone out.
_DEV_FALLBACK_JWT_SECRET = secrets.token_urlsafe(32)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: str = ""
    model_name: str = "gpt-4o-mini"
    spend_cap_usd_per_day: float = 3.0

    # Per-IP demo rate limit (see app/security/rate_limit.py). Tight defaults
    # suit a public deploy; raise these in .env for local practice/demoing.
    rate_limit_per_hour: int = 30
    rate_limit_per_day: int = 100

    # Per-IP limit on /api/auth/signup and /api/auth/login specifically —
    # tighter and shorter-window than the general demo limit above, since
    # these are the credential-guessing surface (brute-forcing a password).
    auth_rate_limit_per_minute: int = 10

    database_url: str = f"sqlite+aiosqlite:///{BACKEND_DIR / 'mock_bank.db'}"

    # Login/session signing (see app/security/auth.py).
    jwt_secret: str = _DEV_FALLBACK_JWT_SECRET
    jwt_expire_hours: int = 24 * 7


settings = Settings()

if settings.jwt_secret == _DEV_FALLBACK_JWT_SECRET:
    warnings.warn(
        "JWT_SECRET is not set — using a random per-process secret, so all "
        "login sessions will be invalidated on restart. Set JWT_SECRET in "
        "backend/.env for anything beyond local demoing.",
        stacklevel=1,
    )
