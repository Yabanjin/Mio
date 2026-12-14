"""Display-only events. No changes to recognition, prompts or authorization."""
import json
import logging
import os
import sys
import threading
import time
import uuid

PREFIX = "@@MIO_CHAT@@"
_token = os.environ.get("MIO_UI_TOKEN", "")
_lock = threading.RLock()
_mode = "SLEEP MODE"
_generation = 0
_last_state = None
_last_state_sent = 0.0
_provider = 'MIO LOCAL'
_last_human = None
_memory_turn = ()


def emit(kind, **values):
    if not _token:
        return
    with _lock:
        event = dict(kind=kind, mode=_mode, generation=_generation, provider=_provider)
        event.update(values)
        event["token"] = _token
        try:
            # Previous console prints may have left an unfinished line.
            sys.stdout.write("\n" + PREFIX + json.dumps(event, ensure_ascii=False) + "\n")
            sys.stdout.flush()
        except (OSError, ValueError):
            pass  # A closed display must not change conversation decisions.


def state(active, generation, ready=True, child_mode=False, family_mode="Normal", provider='MIO LOCAL', mode_name=''):
    global _mode, _generation, _last_state, _provider, _last_state_sent
    with _lock:
        _mode = "ACTIVE MODE" if active else "SLEEP MODE"
        _generation = generation
        _provider = provider
        value = (_mode, generation, bool(ready), bool(child_mode), family_mode, provider, mode_name)
        now = time.monotonic()
        if value == _last_state and now - _last_state_sent < 5.0:
            return
        _last_state = value
        _last_state_sent = now
        emit("state", ready=ready, child_mode=child_mode, family_mode=family_mode, provider=provider, mode_name=mode_name)


def message(key, text, names=(), *, complete=False, mio=False, sources=(), stt_confidence=None, memory_eligible=True, images=(), consultation_route=(), image_exchange=""):
    global _last_human, _memory_turn
    names = tuple(names)
    image_exchange = image_exchange or (key if images and not mio else "")
    from memory_content_filter import automatic_message
    memory_eligible = memory_eligible and not automatic_message(key,text,names,mio)
    if complete and not mio:
        with _lock:
            _last_human = (key, text)
    if complete and mio and key.startswith(('reply-', 'consultation-', 'liaison-', 'memory-pending-')):
        with _lock:
            if _memory_turn and key not in _memory_turn:
                _memory_turn += (key,)
                from long_term_memory import link_memory_turn
                link_memory_turn(_memory_turn[0],key)
    if complete and names != ('Interface',):  # program notices are shown, never archived
        try:
            from long_term_memory import record
            record(key, text, names, mio=mio, stt_confidence=stt_confidence, memory_eligible=memory_eligible, image_exchange=image_exchange)
            if images and not mio:
                from long_term_memory import record_images
                record_images(key, images)
            from history_format_cache import schedule_prepare
            schedule_prepare()
        except Exception:
            logging.warning('Long-term journal: message not recorded; check the local storage.', exc_info=True)
    emit("message", key=key, text=text, names=list(names),
         stage="FINAL TEXT" if complete else "PRE-PROCESSING", mio=mio, sources=list(sources), stt_confidence=stt_confidence, memory_eligible=memory_eligible, images=list(images), consultation_route=list(consultation_route), img=bool(image_exchange), image_exchange=image_exchange)


def notice(key, text):
    """A sentence of the program, shown in the chat and kept nowhere: neither history nor memory."""
    emit('message', key=key + '-' + uuid.uuid4().hex[:8], text=text, names=['Interface'], stage='FINAL TEXT', mio=True, sources=[],
         stt_confidence=None, memory_eligible=False, images=[], consultation_route=[], img=False, image_exchange='')


def begin_memory_turn(user_key, reply_key):
    global _memory_turn
    with _lock:
        _memory_turn = (user_key, reply_key)
    from long_term_memory import link_memory_turn
    link_memory_turn(user_key,reply_key)


def exclude_stopped_turn():
    global _memory_turn
    with _lock:
        keys, _memory_turn = _memory_turn, ()
    if keys:
        from long_term_memory import exclude_messages
        exclude_messages(keys)
        emit('memory_excluded', keys=list(keys), reason='stopped')
        # The question stays visible (to copy and correct a transcription) but leaves memory;
        # Mio's reply bubbles (reply, consultation...) disappear from the chat window.
        for key in keys[1:]:
            emit('remove', key=key)
    return bool(keys)


class ChatErrors(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.ERROR:
            emit("error", key=uuid.uuid4().hex, technical=True,
                 text=(record.getMessage().splitlines() or ['Mio engine error'])[0][:300])


def install_error_handler():
    if _token:
        logging.getLogger().addHandler(ChatErrors(level=logging.ERROR))
