"""Shared pytest fixtures. Points the app at an isolated on-disk SQLite file
(not backend/mock_bank.db) *before* any `app.*` module is imported, since
app/db/session.py builds its engine from settings.database_url at import time.
"""

import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

_TEST_DB_PATH = Path(tempfile.gettempdir()) / "identifi_demo_test.db"
os.environ.setdefault("DATABASE_URL", f"sqlite+aiosqlite:///{_TEST_DB_PATH}")
# The seeded_db fixture reseeds before every test — skip the bulk-realism
# customer batch here (irrelevant to correctness tests) so that isolation
# doesn't cost thousands of extra row-inserts dozens of times per run.
os.environ.setdefault("SEED_BULK_CUSTOMER_COUNT", "0")

from app.db.seed import seed_db  # noqa: E402


@pytest.fixture()
async def seeded_db():
    """Drops/recreates and re-seeds the test DB before each test for isolation."""
    await seed_db()
    yield
