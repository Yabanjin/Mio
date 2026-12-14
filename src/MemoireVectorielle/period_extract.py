"""Time period of a user message, read by Mio's own engine with a tiny prompt.

The model only classifies the time reference into a short code (any language); the program computes
the dates from today. Used in parallel with the memory search, as a soft filter (see journal_periods.read).
"""
import json
import re
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPT = (
    "Classify the time period the user's message refers to. Answer with one short code only, nothing else:\n"
    "D0 today, D-1 yesterday, D-2 the day before yesterday, D-N N days ago, W0 this week, W-1 last week, W-N N weeks ago, "
    "M0 this month, M-1 last month, M-N N months ago, Y0 this year, Y-1 last year, Y-N N years ago, "
    "C1..C12 a named month (C11 = November), N no time period.\n"
    "Only use a code when the message clearly refers to a past or current period of time; otherwise answer N.\n"
    "Examples: hier -> D-1 | la semaine dernière -> W-1 | il y a 3 semaines -> W-3 | last month -> M-1 | 先月 -> M-1 | "
    "先週 -> W-1 | two months ago -> M-2 | en octobre -> C10 | 去年 -> Y-1 | il y a 4 jours -> D-4 | "
    "tu aimes la pizza ? -> N | chante une chanson -> N | what time is it? -> N | 好きな食べ物は？ -> N | change de tenue -> N")
CODE = re.compile(r'\b(?:([DWMY])(-?\d{1,2})|C(\d{1,2})|(N))\b')


def dates(code, today=None):
    """(first day, last day) of a code, or None for N / an invalid code."""
    today = today or date.today()
    match = CODE.fullmatch(code.strip().upper()) if code else None
    if not match or match.group(4):
        return None
    if match.group(3):
        month = int(match.group(3))
        if not 1 <= month <= 12:
            return None
        year = today.year if month <= today.month else today.year - 1
        return date(year, month, 1), date(year + month // 12, month % 12 + 1, 1) - timedelta(days=1)
    unit, offset = match.group(1), int(match.group(2))
    if offset > 0 or offset < -99:
        return None
    if unit == 'D':
        day = today + timedelta(days=offset)
        return day, day
    if unit == 'W':
        start = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
        return start, min(start + timedelta(days=6), today)
    if unit == 'M':
        serial = today.year * 12 + today.month - 1 + offset
        start = date(serial // 12, serial % 12 + 1, 1)
        return start, min(date(start.year + start.month // 12, start.month % 12 + 1, 1) - timedelta(days=1), today)
    return date(today.year + offset, 1, 1), min(date(today.year + offset, 12, 31), today)


def extract(text, timeout):
    """(interval or None, raw code). Same engine, address and key as Mio's conversation."""
    from llm_auth import llm_headers
    from llm_request_config import generation_options
    from http_sessions import http_session
    engine = json.loads((ROOT / 'settings/components/llm.json').read_text(encoding='utf-8-sig'))
    payload = dict(generation_options(engine['model']), model=engine['model'], temperature=0, max_tokens=256, stream=False,  # reasoning models count their thinking here
                   messages=[{'role': 'system', 'content': PROMPT}, {'role': 'user', 'content': text[:500]}])
    response = http_session().post(engine['url'], json=payload, headers=llm_headers(), timeout=(3, timeout))
    response.raise_for_status()
    answer = (response.json()['choices'][0]['message'].get('content') or '').strip()
    found = CODE.search(answer.upper())
    code = found.group(0) if found else ''
    return dates(code), code or answer[:20]
