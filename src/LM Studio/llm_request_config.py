"""Request options for Mio's language model.

* generation_options(model): advanced per-model options (MainApp/config/llm_generation.json), shared by
  conversation and memory requests.
* conversation_options(): reply length of conversation replies.
* conversation_sampling(): temperature and repeat penalty of conversation replies only.
* conversation_effort(model): thinking effort chosen for this model, conversation replies only.

Reply length, temperature and repeat penalty are LLM settings: they live in settings/components/llm.json
(Settings > LLM > Mio's language model), their single source.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = json.loads((ROOT / "MainApp" / "config" / "llm_generation.json").read_text(encoding="utf-8"))


def connection():
    return json.loads((ROOT / 'settings/components/llm.json').read_text(encoding='utf-8-sig'))


def generation_options(model):
    options = dict(CONFIG.get("models", {}).get(model, {}))
    engine = connection().get('engine', 'lmstudio')
    if engine != 'lmstudio':
        options = {key: value for key, value in options.items() if key in {'temperature', 'top_p', 'presence_penalty', 'frequency_penalty', 'seed', 'stop'}}
    if engine == 'openrouter_api':
        # Reasoning models spend max_tokens on thinking first; "low" keeps it to about 20 % so the reply
        # still fits, and "exclude" keeps the thinking out of the stream. Ignored by other models.
        options['reasoning'] = {'effort': 'low', 'exclude': True}
    return options


def conversation_options():
    # Older installations kept the reply length in llm_generation.json.
    value = connection().get('conversation_max_tokens', CONFIG.get('conversation_max_tokens', 1024))
    return {'max_tokens': int(value)}


def conversation_effort(model):
    """Thinking effort chosen by the user (Settings > LLM > Mio's language model). Automatic = nothing added."""
    from llm_effort import chosen
    config = connection()
    engine = config.get('engine', 'lmstudio')
    level = chosen(config, engine, model)
    if not level:
        return {}
    if engine == 'openrouter_api':
        return {'reasoning': {'effort': level, 'exclude': True}}
    return {'reasoning_effort': level}


def conversation_sampling():
    """Temperature and repeat penalty sent with conversation replies (empty setting = nothing sent).
    The repeat penalty goes to LM Studio only; memory tasks never call this."""
    from response_language import optional_repeat_penalty, optional_temperature
    config = connection()
    options = {}
    temperature = optional_temperature(config.get('temperature'))
    if temperature is not None:
        options['temperature'] = temperature
    penalty = optional_repeat_penalty(config.get('repeat_penalty'))
    if penalty is not None and config.get('engine', 'lmstudio') == 'lmstudio':
        options['repeat_penalty'] = penalty
    return options
