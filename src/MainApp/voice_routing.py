"""Configured speech engine selection shared by UI, startup and synthesis."""
import json
from pathlib import Path
from urllib.parse import urlsplit

LANGUAGES = {'French': 'french_engine', 'English': 'english_engine', 'Japanese': 'japanese_engine'}


def uses(value, engine):
    return any(value[key] == engine for key in LANGUAGES.values())


def validate(value):
    for key in LANGUAGES.values():
        if value.get(key) not in ('melo', 'external'):
            raise ValueError(key + ': choose melo or external.')
    for key in ('external_url', 'external_health_url'):
        parsed = urlsplit(value.get(key, ''))
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError(key + ': HTTP(S) address without user name or password required.')
    if value.get('external_format') not in ('text', 'melo', 'openai'):
        raise ValueError('External voice format: choose text, melo or openai.')
    codes = value.get('language_codes')
    if not isinstance(codes, dict) or any(not isinstance(codes.get(name), str) or not codes[name].strip() for name in LANGUAGES):
        raise ValueError('A language code is required for French, English and Japanese.')
    for key in ('external_model', 'external_voice'):
        if not isinstance(value.get(key), str):
            raise ValueError(key + ': text expected here.')
    if (uses(value, 'external') and value['external_format'] == 'openai'
            and (not value['external_model'].strip() or not value['external_voice'].strip())):
        raise ValueError('The openai format needs the model and the voice of your server.')
    return value


def load(root):
    return validate(json.loads((Path(root) / 'settings/components/voice_engine.json').read_text(encoding='utf-8-sig')))


def selected(value, language):
    return value[LANGUAGES[language]]


def external_request(value, text, language):
    """(address, JSON body) of one sentence for the external voice server."""
    validate(value)
    kind = value['external_format']
    if kind == 'openai':
        payload = {'input': text, 'model': value['external_model'], 'voice': value['external_voice'], 'response_format': 'wav'}
    elif kind == 'melo':
        payload = {'text': text, 'language': value['language_codes'][language]}
    else:
        payload = {'text': text}
    return value['external_url'], payload
