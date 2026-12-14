"""Database connection, Claude client and shared settings."""

import os
import re
import json
import time
import psycopg2
from anthropic import Anthropic


DB_CONFIG = {
    "dbname": os.environ.get("DB_NAME", "your_db_name"),
    "user": os.environ.get("DB_USER", "your_user"),
    "password": os.environ.get("DB_PASSWORD", "your_password"),
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": os.environ.get("DB_PORT", "5432"),
}

CLAUDE_MODEL = "claude-sonnet-5"

HISTORY_LIMIT = 6  # how many past exchanges to keep when the topic changes

FOCUSED_HISTORY_LIMIT = 20  # a much larger cap while the student stays on

                            # the same programme/module/document -- lets a focused session run
                            # 10+ questions deep without losing earlier context

client = Anthropic()

class _ReconnectingConnection:
    # The handbook database connection, made safe for a hosted server.
    CHECK_EVERY_S = 30

    def __init__(self, config):
        self._config = config
        self._conn = None
        self._pid = None
        self._last_check = 0.0

    def _open(self):
        self._conn = psycopg2.connect(
            **self._config,
            keepalives=1, keepalives_idle=30, keepalives_interval=10, keepalives_count=3,
        )
        self._conn.autocommit = True
        self._pid = os.getpid()
        self._last_check = time.monotonic()

    def _live(self):
        if self._pid != os.getpid():
            # we are in a new gunicorn worker (a copy of the process that opened the
            # connection): never share it -- over SSL that corrupts it.
            self._conn = None
        if self._conn is None or self._conn.closed:
            self._open()
        elif time.monotonic() - self._last_check > self.CHECK_EVERY_S:
            try:
                with self._conn.cursor() as cur:
                    cur.execute("SELECT 1")
                self._last_check = time.monotonic()
            except (psycopg2.OperationalError, psycopg2.InterfaceError):
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._open()
        return self._conn

    def cursor(self, *args, **kwargs):
        return self._live().cursor(*args, **kwargs)

    @property
    def autocommit(self):
        return True

    @autocommit.setter
    def autocommit(self, value):
        pass  # always on (see the class description)

    def close(self):
        if self._conn is not None and not self._conn.closed and self._pid == os.getpid():
            self._conn.close()

conn = _ReconnectingConnection(DB_CONFIG)

def extract_text(response):
    # All text blocks of a reply joined together (a reply can contain more than one text block).
    return "".join(block.text for block in response.content if block.type == "text")

def _parse_json_reply(raw):
    # Pulls the JSON object out of Claude's reply even when it is wrapped in ```json fences or
    # has a sentence before/after it ("Here is the extracted data
    text = (raw or "").strip()
    if not text:
        raise ValueError("Claude returned an empty reply")
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.MULTILINE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    if start == -1:
        raise ValueError(f"Claude's reply contained no JSON. It started with: {text[:120]!r}")
    obj, _ = json.JSONDecoder().raw_decode(text[start:])
    return obj
