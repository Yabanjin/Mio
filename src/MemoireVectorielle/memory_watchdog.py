"""Memory watchdog: periodic health snapshot of the memory tasks, written for debugging.

Never restarts or repairs anything. One JSON line per check in logs/details/memory_watchdog.jsonl;
the chat bar gets one 'Memory stuck' message when work stops moving, and 'Memory working again' after.
Thresholds: settings/components/memory_watchdog.json.
"""
import json
import logging
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / 'settings/components/memory_watchdog.json'
FAILURE_PATH = ROOT / 'logs/memory-last-compaction-failure.json'
JOURNAL_DB = ROOT / 'MemoireVectorielle/Memoire long therme/chat.sqlite3'
KEYS = ('check_seconds', 'journal_stuck_minutes', 'extraction_stuck_minutes')
_thread = None
_log = None


def settings():
    values = json.loads(CONFIG_PATH.read_text(encoding='utf-8-sig'))
    bad = [k for k in KEYS if type(values.get(k)) is not int or values[k] <= 0]
    if bad:
        raise ValueError('memory_watchdog.json: positive whole numbers required for ' + ', '.join(bad))
    return values


def _logger():
    global _log
    if _log is None:
        from log_policy import handler
        logger = logging.getLogger('mio.memory.watchdog')
        logger.setLevel(logging.INFO)
        logger.propagate = False
        logger.addHandler(handler(ROOT / 'logs/details/memory_watchdog.jsonl'))
        _log = logger
    return _log


def _last_failure():
    try:
        data = json.loads(FAILURE_PATH.read_text(encoding='utf-8-sig'))
        return {'time': data.get('time'), 'day': data.get('day'), 'model': data.get('model'), 'error': str(data.get('error', '')).strip()[:300]}
    except (OSError, ValueError):
        return None


def _last_success():
    try:
        with sqlite3.connect(f'file:{JOURNAL_DB.as_posix()}?mode=ro', uri=True, timeout=5) as db:
            row = db.execute('SELECT created, day, tier FROM evolving_journal ORDER BY id DESC LIMIT 1').fetchone()
        return {'time': row[0], 'day': row[1], 'tier': row[2]} if row else None
    except sqlite3.Error as error:
        return {'error': str(error)}


def snapshot(queue_statistics, worker_alive):
    import long_term_memory
    journal_on = long_term_memory.config()['enabled']
    return {
        'journal_enabled': journal_on,
        'journal_pending_day': long_term_memory.pending() if journal_on else None,
        'last_compaction': _last_success(),
        'last_compaction_failure': _last_failure(),
        'queues': {p: {'pending': c, 'oldest_seconds': round(a)} for p, (c, a) in queue_statistics().items()},
        'worker_alive': worker_alive(),
    }


def reasons(state, limits, journal_waiting_since, now):
    found = []
    if not state['worker_alive']:
        found.append('memory worker stopped')
    if journal_waiting_since is not None and now - journal_waiting_since > limits['journal_stuck_minutes'] * 60:
        found.append(f"journal summary pending for {round((now - journal_waiting_since) / 60)} min (day {state['journal_pending_day']})")
    for provider, queue in state['queues'].items():
        if queue['pending'] and queue['oldest_seconds'] > limits['extraction_stuck_minutes'] * 60:
            found.append(f"{provider} extraction queue: {queue['pending']} waiting, oldest {round(queue['oldest_seconds'] / 60)} min")
    return found


def _run(queue_statistics, worker_alive, notify, closed):
    stuck, journal_waiting_since = False, None
    while not closed.is_set():
        wait = 300
        try:
            limits = settings()
            wait = limits['check_seconds']
            now = time.monotonic()
            state = snapshot(queue_statistics, worker_alive)
            if state['journal_pending_day'] is None:
                journal_waiting_since = None
            elif journal_waiting_since is None:
                journal_waiting_since = now
            found = reasons(state, limits, journal_waiting_since, now)
            _logger().info(json.dumps(dict(time=datetime.now().astimezone().isoformat(timespec='seconds'),
                                           state='stuck' if found else 'ok', reasons=found, **state),
                                      ensure_ascii=False, default=str))
            if found and not stuck:
                notify('local', 'Memory stuck', reasons=found)
            elif stuck and not found:
                notify('local', 'Memory working again')
            stuck = bool(found)
        except Exception as error:
            logging.warning('Memory watchdog: check impossible (%s).', error, exc_info=True)
            try:
                _logger().info(json.dumps(dict(time=datetime.now().astimezone().isoformat(timespec='seconds'),
                                               state='check_failed', error=f'{type(error).__name__}: {error}'), ensure_ascii=False))
            except Exception:
                pass
        closed.wait(wait)


def start(queue_statistics, worker_alive, notify, closed):
    """Start once per process; stops with the memory worker's closed event."""
    global _thread
    if _thread is not None and _thread.is_alive():
        return
    _thread = threading.Thread(target=_run, args=(queue_statistics, worker_alive, notify, closed),
                               daemon=True, name='Mio-Memory-Watchdog')
    _thread.start()
