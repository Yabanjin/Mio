"""Prepare one bounded local-memory excerpt at interface startup; no model calls."""
import json
import hashlib
import logging
import os
from datetime import date, datetime
from pathlib import Path
import threading
import time

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / 'logs/memory-startup-context.json'
_lock = threading.Lock()
_started = False
# Mio's recent history, read once and kept for the session; read again only when a message is added,
# linked or stopped (and then only the recent end of the archive, never months of chat).
_session_history = None


def forget():
    """Called when the archive changes (new message, link, stop): the next turn reads the recent end again."""
    global _session_history
    _session_history = None


def session_end(stamp, today=None):
    """Dated mark placed in Mio's history after the last exchange of the previous session (before her restart).
    It is an ordinary record of the list: counted in the history size, and dropped like the others when it is full."""
    clock = json.loads((ROOT / 'MainApp/config/horloge.json').read_text(encoding='utf-8'))
    names, ended = clock['names'], datetime.fromisoformat(stamp).astimezone()
    days = ((today or date.today()) - ended.date()).days
    ago = names['today'] if days <= 0 else names['yesterday'] if days == 1 else names['days_ago'].format(days=days)
    return {'role': 'program', '_speaker': 'program', '_session_end': True, 'content': clock['session_end_message'].format(
        weekday=names['weekdays'][ended.weekday()], day=ended.day, month=names['months'][ended.month - 1],
        year=ended.year, hour=ended.hour, minute=f'{ended.minute:02d}', ago=ago)}


def last_exchanges(only=None, budget=None, scan_limit=None):
    """Latest complete exchanges kept on this computer. only: names of one assistant (GPT or Gemini) to
    rebuild its own history; budget: tokens to load (default: Mio's history setting)."""
    from long_term_memory import database, image_note
    from speaker_labels import without_speaker_label
    turns = []
    with database() as db:
        from context_budget import local_profile
        _wanted = budget or local_profile()['reserves']['conversation_history']
        # Only the recent end of the archive: enough messages for the history size, never the whole two months.
        window = max(400, int(_wanted) // 5)
        humans = db.execute("""SELECT h.id,h.key,h.time,h.speaker,h.text FROM memory_messages h
            WHERE h.id >= (SELECT COALESCE(MAX(id), 0) FROM messages) - ?
            AND json_extract(h.speaker,'$.role')='user' AND EXISTS (
              SELECT 1 FROM memory_messages r LEFT JOIN memory_links l ON l.key=r.key
              WHERE r.id > h.id AND r.id <= h.id + 60  -- replies follow their question closely
              AND json_extract(r.speaker,'$.role')='assistant'
              AND (l.human_key=h.key OR (l.key IS NULL AND replace(r.key,':reply-',':user-')=h.key)))
            ORDER BY h.id DESC""", (window,))
        from context_budget import estimate
        profile = local_profile()
        # Load enough for the user's history setting; the final selector keeps it within that setting.
        budget = budget or max(profile['short_history_target'], profile['reserves']['conversation_history'])
        groups, used, marked = [], 0, False
        namespace = hashlib.sha256(os.environ.get('MIO_UI_TOKEN', str(os.getpid())).encode()).hexdigest()[:16] + ':'
        for scanned, (row_id, key, stamp, speaker, text) in enumerate(humans):
            if scan_limit and scanned >= scan_limit:
                break  # GPT / Gemini: only the recent past is searched, so start-up stays fast
            replies = db.execute("""SELECT m.time,m.speaker,m.text FROM memory_messages m
                LEFT JOIN memory_links l ON l.key=m.key
                WHERE m.id > ? AND m.id <= ? + 60
                AND json_extract(m.speaker,'$.role')='assistant'
                  AND (l.human_key=? OR (l.key IS NULL AND replace(m.key,':reply-',':user-')=?))
                ORDER BY m.id""", (row_id, row_id, key, key)).fetchall()
            if only:
                replies = [r for r in replies if set(json.loads(r[1]).get('names', [])) & only]
            if not replies:
                continue
            metadata = json.loads(speaker)
            names = ', '.join(metadata.get('names', []))
            group = [{'role':'user', '_speaker': names or 'Unidentified user', 'content':text, **({'_image_exchange': metadata.get('image_exchange') or key} if metadata.get('img') or metadata.get('image_exchange') else {})}]
            if '_image_exchange' in group[0]:
                note = image_note(db, key)
                if note:
                    group[0]['_image_note'] = note
            for when, author, reply in replies:
                metadata = json.loads(author)
                names = ', '.join(metadata.get('names', []))
                content = reply
                if names == 'Mio' or only:
                    content = without_speaker_label(content, names) if only else without_speaker_label(content, 'Mio')
                elif names and not content.startswith('[' + names + ']'):
                    content = '[' + names + ']\n' + content
                group.append({'role':'assistant', '_speaker': names or 'assistant', 'content':content, **({'_image_exchange': metadata.get('image_exchange') or key} if metadata.get('img') or metadata.get('image_exchange') else {})})
            if not marked and not only and not key.startswith(namespace):
                marked = True  # newest exchange written before this start of Mio
                try:
                    group.append(session_end(when))
                except (OSError, ValueError, KeyError, TypeError):
                    logging.warning('Date of the previous session unavailable; history kept.', exc_info=True)
            cost = sum(estimate(m['content'] + m.get('_image_note', '')) + 12 for m in group)
            groups.append(group)
            used += cost
            if used > budget:
                break  # Include this boundary group; the final selector admits records individually.
        turns = [message for group in reversed(groups) for message in group]
    return turns


def prepare():
    global _started
    with _lock:
        if _started:
            return
        _started = True
    def work():
        started = time.monotonic()
        try:
            from log_policy import prune_legacy
            prune_legacy()
            try:
                from evolving_journal import purge_chat
                purge_chat()
            except Exception:
                logging.warning('Monthly chat cleanup unavailable; archives kept.', exc_info=True)
            from long_term_memory import config
            settings = config()
            from vector_memory_client import memory_instruction
            # Validate/read the general local profile through its usual budgeted consumer.
            memory_instruction([], provider='local')
            text = ''
            if settings['enabled']:
                from journal_periods import read
                text = read({})['text']
            value = {'version': 3, 'day': date.today().isoformat(), 'settings': settings, 'text': text}
            CACHE.parent.mkdir(parents=True, exist_ok=True)
            temporary = CACHE.with_name(CACHE.name + '.' + str(os.getpid()) + '.tmp')
            try:
                temporary.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
                os.replace(temporary, CACHE)
            finally:
                temporary.unlink(missing_ok=True)
            from history_format_cache import schedule_prepare
            schedule_prepare()
            logging.info('General context and memories prepared at startup in %.3f s.', time.monotonic()-started)
        except Exception:
            logging.exception('Initial memory preparation unavailable; conversation kept.')
    threading.Thread(target=work, name='MioStartupContext', daemon=True).start()


def prepared(settings):
    try:
        value = json.loads(CACHE.read_text(encoding='utf-8'))
        if value['day'] == date.today().isoformat() and value['settings'] == settings:
            return value['text']
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return ''


def provider_exchanges(provider):
    """GPT / Gemini history reloaded at start, within their own history size; [] when the switch is off.
    Direct search of that assistant's latest replies, then their questions (fast, even with a long archive)."""
    from long_term_memory import chat_history_enabled, database, image_note
    from chat_images import history_mark
    if not chat_history_enabled():
        return []
    from context_budget import read_json, estimate
    from speaker_labels import without_speaker_label
    tokens = int(read_json(ROOT / 'MainApp/config/context_allocations.json')['online']['history_tokens'][provider])
    names = {'gpt': ('GPT',), 'gemini': ('Gemini', 'Geminy')}[provider]
    found = ' OR '.join("json_extract(r.speaker,'$.names') LIKE ?" for _ in names)
    pairs, used = [], 0
    with database() as db:
        replies = db.execute(f"""SELECT r.key, r.speaker, r.text, COALESCE(l.human_key, replace(r.key, ':reply-', ':user-'))
            FROM memory_messages r LEFT JOIN memory_links l ON l.key=r.key
            WHERE json_extract(r.speaker,'$.role')='assistant' AND ({found})
            ORDER BY r.id DESC LIMIT 400""", ['%"' + name + '"%' for name in names]).fetchall()
        for key, speaker, reply, human_key in replies:
            human = db.execute('SELECT text FROM memory_messages WHERE key=?', (human_key,)).fetchone()
            if not human:
                continue
            author = ', '.join(json.loads(speaker).get('names', []))
            note = image_note(db, human_key)
            pair = [{'role': 'user', 'content': (history_mark(note) + '\n' if note else '') + human[0]},
                    {'role': 'assistant', 'content': without_speaker_label(reply, author)}]
            cost = sum(estimate(m['content']) + 12 for m in pair)
            if used + cost > tokens:
                break
            pairs.append(pair)
            used += cost
    # Plain messages, oldest first, like the history built during a session (online APIs refuse unknown fields).
    return [message for pair in reversed(pairs) for message in pair]


def previous_exchanges():
    # Recent chat history (Settings > Mio's memory), independent from the journal and from online privacy:
    # the latest messages, kept on this computer, are reloaded even after a restart.
    from long_term_memory import chat_history_enabled
    if not chat_history_enabled():
        return []
    global _session_history
    rows = _session_history
    if rows is None:  # first turn, or the archive changed since: read its recent end once
        rows = _session_history = last_exchanges()
    return [dict(row) for row in rows]
