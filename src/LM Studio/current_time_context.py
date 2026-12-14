"""Current date and time for Mio, given discreetly at every turn; never written into chat history or memory.

Tested on 6 Dec 2026 (Qwen3-VL 8B, real requests): with the time always given and the instruction "use it only
when asked", Mio answered time questions phrased freely (no keyword list needed) and stayed silent about the
time otherwise. The time line is written plainly (weekday, day, month, year, time, part of day, weekend),
with the names set in MainApp/config/horloge.json.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

CONFIG = json.loads((Path(__file__).resolve().parent.parent / "MainApp" / "config" / "horloge.json").read_text(encoding="utf-8"))


def time_line(now=None):
    """Plain current date and time, e.g. "Sunday 6 December 2026, 11:15 — morning, weekend"."""
    now = now or datetime.now().astimezone()
    names = CONFIG["names"]
    part = ("morning" if 6 <= now.hour < 12 else "afternoon" if 12 <= now.hour < 18
            else "evening" if 18 <= now.hour < 23 else "night")
    return CONFIG["time_format"].format(
        weekday=names["weekdays"][now.weekday()], day=now.day, month=names["months"][now.month - 1],
        year=now.year, hour=now.hour, minute=f"{now.minute:02d}", part=names["parts"][part],
        kind=names["weekend"] if now.weekday() >= 5 else names["weekday"])


def with_current_time(messages, *, user_text=None):
    """Add the current time to the system prompt (user_text is kept for callers; no keyword is needed)."""
    if not CONFIG["enabled"]:
        return messages
    instruction = CONFIG["instruction"].format(time=time_line())
    # Same per-clock ceiling as before; never borrow from another block.
    from context_budget import estimate, ContextLimitExceeded
    used = estimate(instruction)
    if used > 256:
        raise ContextLimitExceeded(f'Clock context: {used} / 256 tokens.')
    logging.info('Time context added: discreet clock, tokens=%s/256', used)
    # One leading system message, never a system inside history; repair instructions merged too.
    systems = [message['content'] for message in messages if message.get('role') == 'system']
    result = [dict(message) for message in messages if message.get('role') != 'system']
    # Keep local memory guidance adjacent to its data, at the end even on repairs.
    tail = next((getattr(message, 'memory_tail', '') for message in messages
                 if message.get('role') == 'system' and getattr(message, 'memory_tail', '')), '')
    if systems and systems[0].startswith('<prompt>\n') and '\n</prompt>' in systems[0]:
        prompt_body, after_prompt = systems[0].split('\n</prompt>', 1)
        content = "\n\n".join([prompt_body, *systems[1:], instruction]) + '\n</prompt>' + after_prompt
    elif tail and systems and systems[0].endswith(tail):
        systems[0] = systems[0][:-len(tail)].rstrip()
        content = "\n\n".join([*systems, instruction, tail])
    else:
        content = "\n\n".join([*systems, instruction])
    result.insert(0, {"role": "system", "content": content})
    return result
