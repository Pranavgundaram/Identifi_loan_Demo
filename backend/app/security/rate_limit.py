"""Per-IP rate limiting (slowapi, in-memory storage). See docs/PLAN.md Section E."""

from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import settings

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[
        f"{settings.rate_limit_per_day}/day",
        f"{settings.rate_limit_per_hour}/hour",
    ],
)
