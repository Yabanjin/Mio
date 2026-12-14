"""Disposable disk cache; no persistent in-process text cache."""
import hashlib
import json
import sqlite3
from pathlib import Path

CACHE_PATH = Path(__file__).resolve().parent.parent / 'logs/history-format-cache.sqlite3'
VERSION = 2  # Increase if formatting or token estimation changes.

class DiskCache:
    def __enter__(self):
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(CACHE_PATH, timeout=5)
        self.db.execute('PRAGMA cache_size=-64')
        self.db.execute('PRAGMA mmap_size=0')
        self.db.execute('CREATE TABLE IF NOT EXISTS formatted (key TEXT PRIMARY KEY, content TEXT NOT NULL, cost INTEGER NOT NULL)')
        return self

    def get(self, row, index, render):
        from context_budget import estimate
        source = [VERSION, row.get('_speaker'), row.get('role'), row.get('content', ''),
                  row.get('_history_hour'), row.get('_image_note') or bool(row.get('_image_exchange'))]
        key = hashlib.sha256(json.dumps(source, ensure_ascii=False).encode('utf-8')).hexdigest()
        found = self.db.execute('SELECT content, cost FROM formatted WHERE key=?', (key,)).fetchone()
        if found is not None:
            return found
        text = render()
        cost = estimate(text)
        self.db.execute('INSERT OR REPLACE INTO formatted VALUES (?, ?, ?)', (key, text, cost))
        return text, cost

    def __exit__(self, kind, value, traceback):
        try:
            if kind is None:
                self.db.commit()
            else:
                self.db.rollback()
        finally:
            self.db.close()


# Only scheduling flags stay in memory; formatted messages remain on disk.
import threading
import logging
_prepare_lock = threading.Lock()
_prepare_running = False
_prepare_pending = False


def prepare_recent():
    from startup_context import previous_exchanges
    from context_sections import _format_history_message
    rows = previous_exchanges()  # Same eligibility/Stop filters as injection.
    with DiskCache() as cache:
        for index, row in enumerate(rows):
            cache.get(row, index, lambda row=row, index=index: _format_history_message(row, index))


def schedule_prepare():
    """Coalesce changes into one short-lived background job, never a polling loop."""
    global _prepare_running, _prepare_pending
    with _prepare_lock:
        _prepare_pending = True
        if _prepare_running:
            return
        _prepare_running = True
    def work():
        global _prepare_running, _prepare_pending
        while True:
            with _prepare_lock:
                if not _prepare_pending:
                    _prepare_running = False
                    return
                _prepare_pending = False
            try:
                prepare_recent()
            except Exception:
                logging.warning('History disk preformat unavailable; on-demand formatting retained.', exc_info=True)
    threading.Thread(target=work, name='MioHistoryDiskPrepare', daemon=True).start()
