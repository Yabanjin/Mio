"""Timestamped chat and resumable daily condensation using the existing worker."""
import hashlib
import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIRECTORY = Path(__file__).parent / 'Memoire long therme'
CONFIG_PATH = DIRECTORY / 'settings.json'
LOCK = threading.RLock()
_retry_at = 0.0
_consultation = None


def register_consultation(commands):
    """Initialize automatic journal recall without a model-visible memory command."""
    global _consultation
    import importlib.util
    spec = importlib.util.spec_from_file_location('mio_daily_consultation', DIRECTORY / 'consultation.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _consultation = module


def automatic_context(query='', previous_reply='', turn_id=None, profile_mode=None):
    return _consultation.automatic(config(), query=query, previous_reply=previous_reply, turn_id=turn_id, profile_mode=profile_mode) if _consultation is not None else ''


def current_context(query, previous_reply='', profile_mode=None):
    """Retrieve for this user message before its conversation request is sent."""
    if not config()['enabled'] or not query.strip():
        return ''
    from journal_periods import read
    # Only the user's own message may trigger the recent-chat search for earlier exchanges.
    return read({'q': query}, previous_reply=previous_reply, profile_mode=profile_mode, recent_first=True)['text']


def close_consultation():
    if _consultation is not None:
        _consultation.close()


def config():
    value = json.loads(CONFIG_PATH.read_text(encoding='utf-8-sig'))
    validate(value)
    if value['enabled'] and not (memory_switch_on() and engine_allows_memory()):
        value = dict(value, enabled=False)
    return value


def memory_switch_on():
    """Main memory switches (General > Modules and Mio's memory > Memory switches): off, the diary stops as well."""
    for name, key in (('settings/modules.json', 'vector_memory'), ('MainApp/config/memoire_vectorielle.json', 'enabled')):
        try:
            if json.loads((ROOT / name).read_text(encoding='utf-8-sig')).get(key, True) is False:
                return False
        except (OSError, ValueError):
            pass
    return True


def engine_allows_memory():
    """Settings > LLM: with an online engine (ChatGPT plan, external server) the journal is off
    unless "Use long-term memory with this engine" is on. Nothing stored is deleted."""
    import sys
    if str(ROOT / 'MainApp') not in sys.path:
        sys.path.append(str(ROOT / 'MainApp'))
    from engine_privacy import local_memory_allowed
    return local_memory_allowed()


def validate(value):
    import math
    if type(value.get('exclude_calendar_facts')) is not bool:
        raise ValueError('exclude_calendar_facts: on or off required')
    if type(value.get('recall_mio_words')) is not bool:
        raise ValueError('Recall of Mio’s own words: on or off required.')
    if type(value.get('keyword_recall_enabled')) is not bool:
        raise ValueError('Recall by keywords: on or off required.')
    if type(value.get('recall_enabled')) is not bool:
        raise ValueError('Automatic recall: on or off required.')
    for key in ('recall_min_seconds', 'recall_max_seconds'):
        number = value.get(key)
        if type(number) not in (int, float) or not math.isfinite(number) or number < 0:
            raise ValueError((str(key) + ': delay of zero or more required.'))
    if value['recall_max_seconds'] < value['recall_min_seconds'] or value['recall_max_seconds'] <= 0:
        raise ValueError('Recall: the maximum must be positive and at least equal to the minimum.')
    if type(value.get('period_recall_enabled')) is not bool:
        raise ValueError('period_recall_enabled: on or off required.')
    if type(value.get('period_timeout_seconds')) not in (int, float) or not 0.5 <= value['period_timeout_seconds'] <= 30:
        raise ValueError('period_timeout_seconds: from 0.5 to 30 seconds.')
    if type(value['enabled']) is not bool:
        raise ValueError('Diary switches: on or off required.')
    for key in ('recent_days', 'extra_detail_days', 'monthly_after_days', 'annual_after_months', 'keyword_count', 'compaction_attempts', 'keyword_min_turns', 'keyword_max_turns'):
        if type(value.get(key)) is not int or value[key] < 1:
            raise ValueError((str(key) + ': positive whole number required.'))
    if value['keyword_max_turns'] < value['keyword_min_turns']:
        raise ValueError('Recall by turns: the maximum must be at least equal to the minimum.')
    if value['monthly_after_days'] <= value['recent_days'] + value['extra_detail_days']:
        raise ValueError('The monthly summary must come after the detailed period.')
    for key in ('daily_fill_ratio','daily_context_ratio'):
        ratio = value.get(key)
        if type(ratio) not in (int,float) or not math.isfinite(ratio) or not 0 < ratio <= 1:
            raise ValueError((str(key) + ': fraction above 0, 1 at most.'))
    for key in ('week_prompt', 'month_prompt', 'year_prompt', 'compaction_format_prompt', 'pure_compaction_prompt'):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ValueError((str(key) + ': instruction required.'))
    for key in ('source_tokens', 'summary_tokens', 'retry_seconds'):
        if type(value[key]) is not int or value[key] < 1:
            raise ValueError((str(key) + ': positive whole number required.'))
    for key in ('week_tokens', 'month_tokens', 'year_tokens'):
        if type(value.get(key)) is not int or not 64 <= value[key] <= 1024:
            raise ValueError((str(key) + ': length of an extract, from 64 to 1024 tokens.'))
    if not isinstance(value['prompt'], str) or not value['prompt'].strip():
        raise ValueError('The summary instruction is empty.')
    capacity = json.loads((ROOT / 'settings/components/llm.json').read_text(encoding='utf-8-sig'))['context_length']
    from compaction_context import instruction, validate_instruction_budget
    from evolving_journal import RECOMPACTION_PROMPT
    validate_instruction_budget(value, RECOMPACTION_PROMPT.format(target=min(1500, value["summary_tokens"]), limit=value["summary_tokens"]))
    from context_budget import estimate, prompt_allocation
    engine = json.loads((ROOT / 'settings/components/llm.json').read_text(encoding='utf-8-sig'))
    safety = prompt_allocation('local',engine['model'])['reserves']['template_and_safety_margin']
    if estimate(instruction(value)) + value['summary_tokens'] + safety >= capacity:
        raise ValueError('Daily diary: the instructions and the reply leave no room for the messages. Shorten the instructions or increase the context size.')
    if value['source_tokens'] < 128:
        raise ValueError('source_tokens: at least 128, for the dates and authors plus the text.')
    if value['source_tokens'] + 2 * value['summary_tokens'] + max(len((value['prompt']+'\n'+value[key]+'\n'+value['compaction_format_prompt']).encode('utf-8')) / 2 for key in ('week_prompt','month_prompt','year_prompt')) + 512 > capacity:
        raise ValueError('The part to summarize, the previous summary, the instruction and the reply do not fit in the context.')


@contextmanager
def database():
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    with LOCK:
        connection = sqlite3.connect(DIRECTORY / 'chat.sqlite3', timeout=5)
        try:
            connection.execute('PRAGMA synchronous=FULL')
            connection.execute('PRAGMA secure_delete=ON')
            connection.execute('CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, day TEXT, key TEXT UNIQUE, time TEXT, speaker TEXT, text TEXT)')
            connection.execute('CREATE INDEX IF NOT EXISTS messages_day ON messages(day,id)')
            connection.execute('CREATE TABLE IF NOT EXISTS excluded_messages (key TEXT PRIMARY KEY, reason TEXT NOT NULL)')
            import memory_quality
            memory_quality.schema(connection)
            connection.execute('CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)')
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()


def chat_history_enabled():
    """Settings > Mio's memory > Recent chat history (settings/components/chat_history.json, on by default):
    the latest messages are sent with each request and reloaded after a restart."""
    try:
        return json.loads((ROOT / 'settings/components/chat_history.json').read_text(encoding='utf-8-sig')).get('enabled', True) is True
    except (OSError, ValueError):
        return True


def recording_allowed():
    """Raw messages are kept on this computer when the recent chat history or the journal is on.
    The online-engine privacy switch does not stop this: it only blocks memories, journal recall and summaries."""
    if chat_history_enabled():
        return True
    value = json.loads(CONFIG_PATH.read_text(encoding='utf-8-sig'))
    return value.get('enabled') is True


def record(key, text, names, *, mio=False, timestamp=None, session=None, stt_confidence=None, memory_eligible=True, image_exchange=""):
    if not recording_allowed() or not str(text).strip():
        return
    when = timestamp or datetime.now().astimezone().isoformat(timespec='milliseconds')
    day = when[:10]
    namespace = hashlib.sha256((session if session is not None else os.environ.get('MIO_UI_TOKEN', str(os.getpid()))).encode()).hexdigest()[:16]
    with database() as db:
        if db.execute("SELECT 1 FROM excluded_messages WHERE key=? AND reason='stopped'",(namespace + ':' + key,)).fetchone():
            return  # This turn was stopped and erased; a late write must not bring it back.
        _history_changed()
        db.execute('INSERT OR IGNORE INTO messages(day,key,time,speaker,text) VALUES(?,?,?,?,?)',
                   (day, namespace + ':' + key, when, json.dumps({'names':list(names), 'role':'assistant' if mio else 'user', **({'img':True, 'image_exchange':image_exchange, 'image_context': 'Reply about the supplied image; retain this visual context in memories, not as a real-world event.' if mio else 'User supplied an image with this message; retain this visual context in memories.'} if image_exchange else {})}, ensure_ascii=False), text))
        from memory_content_filter import automatic_message
        if not memory_eligible or automatic_message(key,text,names,mio):
            db.execute('INSERT OR REPLACE INTO excluded_messages VALUES(?,?)',(namespace+':'+key,'automatic_notice'))
        if not mio:
            from memory_quality import record_score
            record_score(db,namespace+':'+key,stt_confidence,key.startswith('user-typed-'))
    _history_changed()  # again once written, so no turn keeps a history read before this message
    # Wake the already existing worker; never start a second one here.
    import sys
    worker = sys.modules.get('vector_memory_client')
    if worker is not None:
        worker.WAKE.set()


def record_images(key, paths):
    namespace = hashlib.sha256(os.environ.get('MIO_UI_TOKEN', str(os.getpid())).encode()).hexdigest()[:16]
    with database() as db:
        db.execute('CREATE TABLE IF NOT EXISTS message_images (key TEXT PRIMARY KEY, paths TEXT NOT NULL)')
        db.execute('INSERT OR REPLACE INTO message_images VALUES(?,?)', (namespace+':'+key, json.dumps(list(paths))))


def record_image_note(key, note):
    """Mio's note of the pictures of this message, for the recent chat history. Erased with its message."""
    if not recording_allowed():
        return
    namespace = hashlib.sha256(os.environ.get('MIO_UI_TOKEN', str(os.getpid())).encode()).hexdigest()[:16]
    with database() as db:
        db.execute('CREATE TABLE IF NOT EXISTS image_notes (key TEXT PRIMARY KEY, note TEXT NOT NULL)')
        db.execute('DELETE FROM image_notes WHERE key NOT IN (SELECT key FROM messages)')
        db.execute('INSERT OR REPLACE INTO image_notes SELECT key, ? FROM messages WHERE key=?', (note, namespace+':'+key))
    _history_changed()


def image_note(db, full_key):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='image_notes'").fetchone():
        return ''
    row = db.execute('SELECT note FROM image_notes WHERE key=?', (full_key,)).fetchone()
    return row[0] if row else ''


def _history_changed():
    """The archive changed: Mio's session history is read again (recent end only) at the next turn."""
    try:
        from startup_context import forget
        forget()
    except ImportError:
        pass


def link_memory_turn(human_key, message_key):
    namespace = hashlib.sha256(os.environ.get('MIO_UI_TOKEN', str(os.getpid())).encode()).hexdigest()[:16]
    with database() as db:
        db.execute('INSERT OR REPLACE INTO memory_links VALUES(?,?)',(namespace+':'+message_key,namespace+':'+human_key))
    _history_changed()


def exclude_messages(keys, reason='stopped'):
    """A stopped exchange is erased from the archive; only its key stays as a stop marker,
    so caches refresh and a late reply of that turn is never recorded again."""
    namespace = hashlib.sha256(os.environ.get('MIO_UI_TOKEN', str(os.getpid())).encode()).hexdigest()[:16]
    _history_changed()
    with database() as db:
        for key in keys:
            full_key = namespace + ':' + key
            db.execute('INSERT OR REPLACE INTO excluded_messages VALUES(?,?)',(full_key,reason))
            if reason == 'stopped':
                for table in ('memory_quality', 'memory_links', 'message_images', 'image_notes'):
                    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                        db.execute(f'DELETE FROM {table} WHERE key=?',(full_key,))
                db.execute('DELETE FROM messages WHERE key=?',(full_key,))
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='journal_evidence'").fetchone():
                db.execute('DELETE FROM journal_evidence WHERE message_key=?',(full_key,))
            if db.execute("SELECT 1 FROM sqlite_master WHERE name='daily_blocks'").fetchone():
                db.execute('DELETE FROM daily_blocks WHERE EXISTS (SELECT 1 FROM messages m WHERE m.key=? AND m.id BETWEEN daily_blocks.first_id AND daily_blocks.last_id)',(full_key,))


def summary_path(day):
    return DIRECTORY / (day + '.json')


def state(day):
    path = summary_path(day)
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'day':day, 'cursor':0, 'offset':0, 'summary':'', 'complete':False}


def pending():
    settings = config()
    if not settings['enabled']:
        return None
    from journal_periods import work
    job = work(settings)
    return job[1] if job else None


def run_one(llm_url, model, quiet, closed, debug):
    from journal_periods import run_one as run_period
    return run_period(llm_url, model, quiet, closed, debug, config())
