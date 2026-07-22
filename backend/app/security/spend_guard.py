"""Rolling daily token-spend cap, defense in depth beyond GCP's billing alert.
In-memory counter, persisted to a small JSON file so a redeploy doesn't reset
it mid-day. See docs/PLAN.md Section E.
"""

import json
import threading
from datetime import datetime, timezone
from pathlib import Path

from app.config import BACKEND_DIR, settings

SPEND_FILE = BACKEND_DIR / "spend_guard_state.json"

# $ per million tokens (input, output). OpenAI pricing.
PRICE_PER_MILLION = {"gpt-4o-mini": (0.15, 0.60), "gpt-4o": (2.50, 10.0)}
DEFAULT_PRICE = (0.15, 0.60)

_lock = threading.Lock()


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _load() -> dict:
    if not SPEND_FILE.exists():
        return {"date": _today_utc(), "spend_usd": 0.0}
    try:
        data = json.loads(SPEND_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return {"date": _today_utc(), "spend_usd": 0.0}
    if data.get("date") != _today_utc():
        return {"date": _today_utc(), "spend_usd": 0.0}
    return data


def _save(data: dict) -> None:
    SPEND_FILE.write_text(json.dumps(data))


def current_spend_usd() -> float:
    with _lock:
        return _load()["spend_usd"]


def is_over_cap() -> bool:
    return current_spend_usd() >= settings.spend_cap_usd_per_day


def record_usage(input_tokens: int, output_tokens: int, model_name: str | None = None) -> float:
    in_price, out_price = PRICE_PER_MILLION.get(model_name or settings.model_name, DEFAULT_PRICE)
    cost = (input_tokens / 1_000_000) * in_price + (output_tokens / 1_000_000) * out_price
    with _lock:
        data = _load()
        data["spend_usd"] += cost
        _save(data)
        return data["spend_usd"]
