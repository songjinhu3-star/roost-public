import contextlib
import hashlib
import json
import os
import sqlite3
import time
import uuid
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(value if isinstance(value, bytes) else dumps(value).encode()).hexdigest()


def uid():
    return uuid.uuid4().hex


DEFAULTS = {
    "chatgpt_account_id": "pi-local-chatgpt", "provider": "chatgpt",
    "screen_model": "", "detail_model": "", "review_model": "", "subscription_task_models": {},
    "max_attempts": 3,
    "role_thinking": {"screen": "minimal", "detail": "low", "review": "low"},
    "review_policy": "selective", "retrieval_limit": 6, "transcript_char_limit": 6200,
}


# Older job fingerprints included these settings even though Pi never used them.
_RETIRED_SETTINGS = frozenset((
    'budget_enabled', 'budget_krw', 'prior_krw', 'prior_confirmed', 'prior_note',
    'safety_krw', 'fx_krw_per_usd', 'fx_basis', 'pricing', 'price_date', 'price_sources',
    'max_output_tokens', 'role_output_tokens',
))


class Store:
    def __init__(self, path=None):
        self.asset_lock=threading.RLock()
        self.root = Path(path or os.environ.get("ROOST_DATA_DIR", ROOT / "roost-data")).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db = self.root / "roost.sqlite3"
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("CREATE TABLE IF NOT EXISTS desk_course_labels(id TEXT PRIMARY KEY,name TEXT NOT NULL)")

    @contextlib.contextmanager
    def connect(self, immediate=False):
        c = sqlite3.connect(self.db, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA busy_timeout=30000")
        try:
            if immediate:
                c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def all(self, sql, args=()):
        with self.connect() as c:
            return [dict(x) for x in c.execute(sql, args)]

    def one(self, sql, args=()):
        rows = self.all(sql, args)
        return rows[0] if rows else None

    def execute(self, sql, args=()):
        with self.connect(True) as c:
            c.execute(sql, args)
