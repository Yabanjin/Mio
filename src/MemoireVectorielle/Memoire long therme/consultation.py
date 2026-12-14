"""Read-only daily-memory consultation. No model, embeddings or file mutation."""
import json
import logging
import queue
import re
import random
import threading
import time
import unicodedata
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIRECTORY = Path(__file__).resolve().parent
_lock = threading.RLock()
_deadline = 0.0
_context = ''
_jobs = queue.Queue(maxsize=1)
_ready = queue.Queue(maxsize=1)
_explicit_jobs = queue.Queue(maxsize=1)
_explicit_ready = queue.Queue(maxsize=1)
_wake = threading.Event()
_thread = None
_last_request = None
_turns_left = None
_turn_signature = None
_startup_used = False


def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFD', str(text).casefold()) if not unicodedata.combining(c))


def authorize(context, args):
    """Mio may consult freely; resolve explicit human time references when present."""
    text = normalize(context.get('user_text',''))
    today = date.today()
    resolved = None
    explicit = re.search(r'\b\d{4}-\d{2}-\d{2}\b',text)
    if explicit:
        resolved = date.fromisoformat(explicit.group())
    elif re.search(r'\bavant[- ]hier\b',text):
        resolved = today-timedelta(days=2)
    elif re.search(r'\bhier\b',text):
        resolved = today-timedelta(days=1)
    elif re.search(r"\b(?:aujourd[’']hui|ce\s+(?:matin|soir)|cette\s+journee)\b",text):
        resolved = today
    else:
        days = ('lundi','mardi','mercredi','jeudi','vendredi','samedi','dimanche')
        matches = [i for i,name in enumerate(days) if re.search(r'\b'+name+r'\b',text)]
        if len(matches) == 1:
            distance = (today.weekday()-matches[0]) % 7
            if distance == 0 and re.search(r'\bdernier\b',text):
                distance = 7
            resolved = today-timedelta(days=distance)
    if resolved is not None:
        args['day'] = resolved.isoformat()
        query = normalize(args.get('q','')).strip()
        if re.fullmatch(r"(?:(?:le|ce)\s+)?(?:avant[- ]hier|hier|aujourd[’']hui|lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche)(?:\s+dernier)?",query):
            args['q'] = ''
    return True


def arguments(value):
    if not isinstance(value, dict) or set(value) - {'q', 'day'}:
        raise ValueError('Memory search accepts only q (subject) and day (YYYY-MM-DD), both optional.')
    query, day = value.get('q', ''), value.get('day', '')
    if not isinstance(query, str) or len(query) > 500 or not isinstance(day, str):
        raise ValueError('Subject: text of 500 characters at most; date: YYYY-MM-DD.')
    if day:
        date.fromisoformat(day)
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
            raise ValueError('Date required: YYYY-MM-DD.')
    return {'q':query.strip(), 'day':day}


def typed(text):
    if not re.match(r'^/mem(?:\s|$)', text.strip(), re.I):
        return None
    query = text.strip()[4:].strip()
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', query):
        return arguments({'day':query})
    return arguments({'q':query})


def read(value, *, randomized=False):
    from journal_periods import read as read_periods
    return read_periods(arguments(value), randomized=randomized)


def _replace(mailbox, value):
    try:
        mailbox.put_nowait(value)
    except queue.Full:
        try:
            mailbox.get_nowait()
        except queue.Empty:
            pass
        try:
            mailbox.put_nowait(value)
        except queue.Full:
            pass


def _worker():
    from journal_periods import read as search
    while True:
        _wake.wait()
        try:
            job = _explicit_jobs.get_nowait()
        except queue.Empty:
            try:
                job = _jobs.get_nowait()
            except queue.Empty:
                _wake.clear()
                if not _jobs.empty() or not _explicit_jobs.empty():
                    _wake.set()
                continue
        if job is None:
            return
        kind, value, previous, signature, profile_mode = job
        started = time.monotonic()
        try:
            result = search(value, require_match=kind=='topic', previous_reply=previous, randomized=kind=='periodic', profile_mode=profile_mode)
            text = result['text'] if result['days'] or kind=='explicit' else ''
            _replace(_explicit_ready if kind=='explicit' else _ready, (kind, signature, result))
            logging.info('Background journal: search %.3f s; days %s; words %s; ready for a next turn.',
                         time.monotonic()-started, result['days'], result.get('keywords',[]))
        except Exception:
            logging.warning('Journal search unavailable; current reply not blocked.', exc_info=True)


def _submit(kind, value, previous, signature, profile_mode=None):
    global _thread
    with _lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_worker, name='MioJournalRecall', daemon=True)
            _thread.start()
    _replace(_explicit_jobs if kind=='explicit' else _jobs, (kind, value, previous, signature, profile_mode))
    _wake.set()


def lookup_signature(config, profile_mode=None):
    from identity_settings import PRIMARY_MODE
    from reranker_config import load
    return json.dumps([config,profile_mode or PRIMARY_MODE,load()],ensure_ascii=False,sort_keys=True)


def automatic(config, *, query='', previous_reply='', turn_id=None, profile_mode=None):
    """Consume ready model results; all retrieval and model work stays off the chat thread."""
    global _deadline, _last_request, _turns_left, _turn_signature
    if not config['enabled']:
        return ''
    signature=lookup_signature(config,profile_mode)
    selected=''
    try:
        kind,saved_signature,result=_explicit_ready.get_nowait()
    except queue.Empty:
        try:kind,saved_signature,result=_ready.get_nowait()
        except queue.Empty:kind,saved_signature,result=None,None,None
    if saved_signature==signature and result:
        from journal_periods import fingerprint
        if result.get('revision')==fingerprint():
            selected=result['text']
    # Legacy key names preserve existing settings and completed compaction cursors.
    # They now control model-based recall frequency; no keyword scoring remains.
    if query and config['keyword_recall_enabled']:
        request=(turn_id,query,signature)
        if request!=_last_request:
            _last_request=request
            if _turn_signature!=signature:
                _turn_signature=signature
                _turns_left=random.randint(config['keyword_min_turns'],config['keyword_max_turns'])
            _turns_left-=1
            if _turns_left<=0:
                _submit('topic',{'q':query},previous_reply,signature,profile_mode)
                _turns_left=random.randint(config['keyword_min_turns'],config['keyword_max_turns'])
    elif config['recall_enabled'] and previous_reply and time.monotonic()>=_deadline:
        _deadline=time.monotonic()+random.uniform(config['recall_min_seconds'],config['recall_max_seconds'])
        _submit('periodic',{'q':previous_reply},'',signature,profile_mode)
    return selected


def request(value):
    from long_term_memory import config
    settings = config()
    if not settings['enabled']:
        raise ValueError('The diary is off: turn it on in Mio’s memory to prepare the recall.')
    _submit('explicit', arguments(value), '', lookup_signature(settings))
    return {'text':'Recherche du journal lancée en arrière-plan ; les souvenirs prêts seront ajoutés à un prochain échange.'}


def close():
    _replace(_explicit_jobs, None)
    _wake.set()

