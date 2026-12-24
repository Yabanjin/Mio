"""Read-only daily-memory consultation. No model, embeddings or file mutation."""
import json
import logging
import queue
import random
import threading
import time

_lock = threading.RLock()
_deadline = 0.0
_jobs = queue.Queue(maxsize=1)
_ready = queue.Queue(maxsize=1)
_wake = threading.Event()
_thread = None
_last_request = None
_turns_left = None
_turn_signature = None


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
            job = _jobs.get_nowait()
        except queue.Empty:
            _wake.clear()
            if not _jobs.empty():
                _wake.set()
            continue
        if job is None:
            return
        value, previous, signature, profile_mode = job
        started = time.monotonic()
        try:
            result = search(value, previous_reply=previous, profile_mode=profile_mode)
            _replace(_ready, (signature, result))
            logging.info('Background journal: search %.3f s; days %s; words %s; ready for a next turn.',
                         time.monotonic()-started, result['days'], result.get('keywords',[]))
        except Exception:
            logging.warning('Journal search unavailable; current reply not blocked.', exc_info=True)


def _submit(value, previous, signature, profile_mode=None):
    global _thread
    with _lock:
        if _thread is None or not _thread.is_alive():
            _thread = threading.Thread(target=_worker, name='MioJournalRecall', daemon=True)
            _thread.start()
    _replace(_jobs, (value, previous, signature, profile_mode))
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
        saved_signature,result=_ready.get_nowait()
    except queue.Empty:
        saved_signature,result=None,None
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
                _submit({'q':query},previous_reply,signature,profile_mode)
                _turns_left=random.randint(config['keyword_min_turns'],config['keyword_max_turns'])
    elif config['recall_enabled'] and previous_reply and time.monotonic()>=_deadline:
        _deadline=time.monotonic()+random.uniform(config['recall_min_seconds'],config['recall_max_seconds'])
        _submit({'q':previous_reply},'',signature,profile_mode)
    return selected


def close():
    _replace(_jobs, None)
    _wake.set()
