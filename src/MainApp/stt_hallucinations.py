"""Editable, local text rules; no network or additional model."""
import json
import logging
import math
import re
from functools import lru_cache
from pathlib import Path

CONFIG = Path(__file__).resolve().parent/'config/stt_hallucinations.json'


def validate(value):
    if not isinstance(value, dict) or not isinstance(value.get('rules'), list):
        raise ValueError('Invented sentences: list of filters required.')
    for row in value['rules']:
        if not isinstance(row, dict) or not isinstance(row.get('text'), str) or not row['text'].strip():
            raise ValueError('Each filter needs a text.')
        for key in ('enabled','use_confidence','unrecognized_only'):
            if type(row.get(key)) is not bool:
                raise ValueError((str(key) + ': on or off required.'))
        percent = row.get('minimum_confidence_percent')
        if type(percent) not in (int,float) or not math.isfinite(percent) or not 0 <= percent <= 100:
            raise ValueError('Filter threshold: number from 0 to 100 %.')
        if type(row.get('minimum_repetitions')) is not int or row['minimum_repetitions'] < 1:
            raise ValueError('Repetitions: whole number, 1 or more.')
        if row.get('match_mode') not in ('exact','repeated') or not isinstance(row.get('description'),str):
            raise ValueError('Filter: choose how the text is compared, and keep the note as text.')
    return value


def compact(text):
    return re.sub(r'[\s。、，,.!！?？…「」『』"\u200b]', '', text.casefold())


@lru_cache(maxsize=1)
def rules():
    return validate(json.loads(CONFIG.read_text(encoding='utf-8-sig')))['rules']


def filter_text(text, confidence=None, identity=None):
    source = compact(text)
    if not source:
        return text
    for row in rules():
        if not row['enabled']:
            continue
        phrase = compact(row['text'])
        if not phrase:
            continue
        pattern = '(?:'+re.escape(phrase)+'){'+str(row['minimum_repetitions'])+',}'
        matched = re.fullmatch(pattern,source) if row['match_mode']=='exact' else re.search(pattern,source)
        if not matched:
            continue
        if row['use_confidence']:
            if confidence is None:
                continue  # Preview waits for the final, verifiable score and identity.
            if confidence*100 >= row['minimum_confidence_percent']:
                continue
        if row['unrecognized_only']:
            if identity is None or identity.get('names'):
                continue
        logging.info('Whisper: invented sentence refused %r; score %s; threshold %s %%; repetitions >= %s.',row['text'],confidence,row['minimum_confidence_percent'],row['minimum_repetitions'])
        return ''
    return text
