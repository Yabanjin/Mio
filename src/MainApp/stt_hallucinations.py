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


LOOP_TIMES = 8  # “no no no” is said by people; the same words eight times in a row are the speech-to-text stuck on noise
_GAP = r'[\s。、，,.!！?？…\-–—]'
LOOP = re.compile(r'(?<!\w)(\w(?:.{0,38}?\w)?)(?:' + _GAP + r'+\1(?!\w)){' + str(LOOP_TIMES - 1) + r',}'  # words with spaces
                  r'|([\u3040-\u30ff\u4e00-\u9fff]{2,20}?)(?:' + _GAP + r'*\2){' + str(LOOP_TIMES - 1) + ',}', re.I | re.S)


def cut_loops(text):
    """Takes off words repeated without end, whatever the score: Whisper is sure of them. The rest of the sentence is kept."""
    while text:
        loop = LOOP.search(text)
        if loop is None:
            return text
        rest = text[loop.end():]
        tail = re.fullmatch(_GAP + r'*(\w*)' + _GAP + '*', rest)  # the last repetition, cut in the middle
        if tail and (loop[1] or loop[2]).casefold().startswith(tail[1].casefold()):
            rest = ''
        text = (text[:loop.start()] + rest).strip()
        logging.info('Whisper: endless repetition removed (%r).', loop[1] or loop[2])
        if not re.search(r'\w', text):
            return ''
    return text


def filter_text(text, confidence=None, identity=None):
    text = cut_loops(text)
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
        # A phrase repeated inside a real sentence: only the repetition goes, the rest was really said.
        between = r'[\s。、，,.!！?？…「」『』"\u200b]*'
        one = between.join(re.escape(c) for c in phrase)
        rest = re.sub('(?:'+one+between+'){'+str(row['minimum_repetitions'])+',}', '', text, flags=re.I).strip()
        if row['match_mode']=='exact' or not compact(rest) or compact(rest)==source:
            return ''
        text, source = rest, compact(rest)
    return text
