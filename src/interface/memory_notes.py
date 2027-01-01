"""Short notes under the memory and image switches: what leaves this computer, in plain words."""

_IMAGES = 'Images are sent over the internet.'

WARNINGS = {
    'online_images': _IMAGES,
    'online_memory': 'Unticked: no memory, only the latest messages are sent. Ticked: your memories are sent over the internet.',
    'images_enabled': _IMAGES,
    'gpt_memory_enabled': 'Unticked: no memory for GPT. Ticked: your conversations are sent to OpenAI.',
    'gemini_memory_enabled': 'Unticked: no memory for Gemini. Ticked: your conversations are sent to Google.',
}

MEMORY_NOTES = {  # plain words: anyone must understand at a glance
    'switch_off': 'Memory off.',
    'local': 'Local memory on.',
    'local_ticked': 'Local memory on.',
    'plan_off': 'Memory off: to turn it on, tick "Use long-term memory with this engine" on the LLM page.',
    'server_off': 'Memory off: to turn it on, tick "Use long-term memory with this engine" on the LLM page.',
    'plan_on': 'Your memories are sent over the internet, to the service you chose.',
    'server_on': 'Your memories are sent over the internet, to the service you chose.',
}


def engine_memory_note(switch_on=True):
    """Shown under Mio's general memory switches when they are on: the LLM page box decides first
    when Mio's engine is online. Returns (text, shown_in_red)."""
    if not switch_on:
        return MEMORY_NOTES['switch_off'], True
    from settings_store import ROOT, read
    llm = read(ROOT / 'settings/components/llm.json')
    engine = llm.get('engine', 'lmstudio')
    allowed = llm.get('online_memory') is True
    if engine == 'lmstudio':
        return (MEMORY_NOTES['local_ticked'] if allowed else MEMORY_NOTES['local']), False
    key = 'plan' if engine == 'chatgpt_plan' else 'server'
    return MEMORY_NOTES[key + ('_on' if allowed else '_off')], True  # online engine: always shown in red
