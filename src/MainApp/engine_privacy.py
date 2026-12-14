"""What Mio may send to an online engine (Settings > LLM).

LM Studio runs on this computer: memory and images stay local, nothing to allow.
The ChatGPT plan and external servers can be online services, so two switches decide,
both off by default:

* online_memory: long-term memory (vector memories and the daily journal) is used,
  stored and summarized by that engine. Off: no long-term memory or journal at all,
  only the latest chat messages are sent to keep some context. Nothing is deleted.
* online_images: screenshots typed in the chat are sent to that engine.

GPT and Gemini (online assistants) use their own switches: gpt_memory_enabled /
gemini_memory_enabled (memoire_vectorielle.json) and images_enabled (their own file).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LLM = ROOT / 'settings/components/llm.json'


def _llm():
    return json.loads(LLM.read_text(encoding='utf-8-sig'))


def local_engine_is_online(config=None):
    """True when Mio's own language model is not LM Studio on this computer."""
    return (config or _llm()).get('engine', 'lmstudio') != 'lmstudio'


def local_memory_allowed(config=None):
    """Long-term memory for Mio's own engine: always for LM Studio, else only when allowed."""
    config = config or _llm()
    return not local_engine_is_online(config) or config.get('online_memory') is True


def local_images_allowed(config=None):
    """Screenshots for Mio's own engine: LM Studio checks vision itself; others only when allowed."""
    config = config or _llm()
    return not local_engine_is_online(config) or config.get('online_images') is True


def provider_images_allowed(provider):
    """Screenshots for GPT or Gemini (Settings > LLM > GPT / Gemini, or the Services menu)."""
    path = ROOT / 'settings/online' / (provider + '.json')
    return json.loads(path.read_text(encoding='utf-8-sig')).get('images_enabled') is True
