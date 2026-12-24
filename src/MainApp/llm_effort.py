"""Thinking effort of the online models: which levels each one offers, and what a conversation reply sends.

The user's choice is kept per model as model_efforts {"engine:model": level}, in settings/components/llm.json for
Mio and in settings/online/gpt.json / gemini.json for the two assistants. No entry = automatic: Mio sends exactly
what she always sent. Memory requests never use this choice.
"""
import json
from pathlib import Path
import re

LEVELS = ('none', 'minimal', 'low', 'medium', 'high', 'xhigh', 'max')  # least to most thinking
CATALOG = Path(__file__).resolve().parent / 'config/llm_efforts.json'
# Engines that take no effort from Mio: LM Studio has its own setting, Anthropic's OpenAI-compatible address
# ignores it, OpenCode documents none.
WITHOUT_EFFORT = ('lmstudio', 'anthropic_api', 'opencode_api')
AUTOMATIC_LOW = ('chatgpt_plan', 'openrouter_api')  # Mio asks these two for "low" when nothing is chosen


def key(engine, model):
    return engine + ':' + model


def ordered(levels):
    return [level for level in LEVELS if level in levels]


def known(engine, model):
    """{'levels': [...], 'default': level or None} of this model, None when they are not known."""
    if engine in WITHOUT_EFFORT:
        return None
    name = model.strip().removeprefix('models/').lower()
    if engine == 'openrouter_api':
        name = name.split('/', 1)[-1].split(':', 1)[0]
    for known_name, row in json.loads(CATALOG.read_text(encoding='utf-8'))['models'].items():
        # A dated or preview version has the levels of its model; "-lite", "-pro"… are other models.
        if re.fullmatch(re.escape(known_name) + r'(-preview|-latest)?(-\d[\d-]*)?', name):
            return {'levels': ordered(row['levels']), 'default': row.get('default')}
    return None


def chosen(config, engine, model):
    """Level chosen by the user for this model, '' = automatic."""
    if engine in WITHOUT_EFFORT:
        return ''
    return (config.get('model_efforts') or {}).get(key(engine, model), '')


def validate(config):
    efforts = config.get('model_efforts', {})
    if not isinstance(efforts, dict) or any(level not in LEVELS for level in efforts.values()):
        raise ValueError('Thinking effort: choose a level of the list.')


def cut_by_thinking(text, max_tokens):
    """True when a reply stopped at its limit with less than half of it visible (about 4 bytes per token,
    which also holds for Japanese)."""
    return len(text.encode('utf-8')) / 4 < max_tokens / 2
