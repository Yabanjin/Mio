"""API key for Mio's own language model server (Settings > LLM > Mio's language model).

* Gemini (Google API key): the same key as the Gemini page (Windows Credential Manager, "gemini").
* OpenAI API (GPT API key): the same key as the GPT page ("gpt").
* Claude (Anthropic API key), OpenRouter and OpenCode Zen: their own key ("anthropic", "openrouter", "opencode").
* Other server: Mio's own key ("mio"), for online servers that need one; local servers need none.
* LM Studio and the ChatGPT plan bridge run on this computer: no key.

A key saved on Mio's page is therefore also the one of the GPT / Gemini page, and the reverse,
so a user of one assistant only enters it once. The key never goes into the project files.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEY_NAMES = {'gemini_api': 'gemini', 'openai_api': 'gpt', 'anthropic_api': 'anthropic', 'openrouter_api': 'openrouter', 'opencode_api': 'opencode'}


def engine():
    try:
        return json.loads((ROOT / 'settings/components/llm.json').read_text(encoding='utf-8-sig')).get('engine', 'lmstudio')
    except (OSError, ValueError):
        return 'lmstudio'


def llm_key(kind=None):
    """Saved key for the engine, or its environment variable from the GPT / Gemini page; '' when none."""
    kind = kind or engine()
    if kind in ('lmstudio', 'chatgpt_plan'):
        return ''
    name = KEY_NAMES.get(kind, 'mio')
    try:
        from online_credentials import read_key
        key = read_key(name)
    except (OSError, ImportError, AttributeError, ValueError):
        key = ''
    if not key and name in ('gemini', 'gpt'):
        import os
        try:
            page = json.loads((ROOT / 'settings/online' / (name + '.json')).read_text(encoding='utf-8-sig'))
            key = os.environ.get(page.get('api_key_environment', ''), '').strip()
        except (OSError, ValueError):
            key = ''
    return key


def llm_headers(kind=None, key=''):
    """HTTP headers for requests to Mio's LLM server: a Bearer token when a key exists.
    key: one just typed and not saved yet; empty = the saved one."""
    kind = kind or engine()
    key = key or llm_key(kind)
    if not key:
        return {}
    headers = {'Authorization': 'Bearer ' + key}
    if kind == 'anthropic_api':  # Anthropic's own model list reads x-api-key; its chat accepts both
        headers.update({'x-api-key': key, 'anthropic-version': '2023-06-01'})
    return headers
