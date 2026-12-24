"""Plain-language Settings: what the user sees on each page.

Everyday pages show only simple fields, each with a plain name and one short sentence.
Fields that are hard to set up stay in their files with their current value and are edited
nowhere else: they are tuned for Mio. Each page has a "Restore default settings" button.

Keys are (file or view name, key path). Nothing here changes a stored value.
"""
from pathlib import Path

# (page file name, key path) -> (plain name, one short sentence)
SIMPLE = {
    ('language.json', ('interface_language',)): ('Menu language', 'Close and reopen Customize to apply it.'),
    ('modules.json', ('local_llm_enabled',)): ('Mio', 'Mio answers with the engine chosen on the LLM page.'),
    ('modules.json', ('voice_input',)): ('Microphone', 'Talk to Mio with the microphone. Unticked: keyboard only.'),
    ('modules.json', ('face_recognition',)): ('Camera', 'Mio recognizes you with the camera.'),
    ('modules.json', ('speech_output',)): ('Mio’s voice', 'Mio reads her replies aloud.'),
    ('modules.json', ('voice_changer',)): ('Voice changer', 'Gives Mio her own personal voice.'),
    ('modules.json', ('vector_memory',)): ('Mio’s memory', 'Mio remembers what you tell her.'),
    ('assistants-enabled.json', ('GPT', 'enabled')): ('GPT', 'Adds the GPT assistant (OpenAI account).'),
    ('assistants-enabled.json', ('Gemini', 'enabled')): ('Gemini', 'Adds the Gemini assistant (Google account).'),
    ('conditions_prompt.json', ('child_avatar_id',)): ('Outfit in child mode', 'Outfit number put on when a child is there. Empty: no change.'),
    # LLM
    ('gpt.json', ('tts_source',)): ('Voice', 'Local Mio voice is free. Provider voice uses your online account.'),
    ('gpt.json', ('provider_instruction',)): ('Personality', 'How this assistant talks and behaves.'),
    ('gpt.json', ('llm_model',)): ('Model', 'The model that writes the replies.'),
    ('gpt.json', ('web_search',)): ('Search the internet', 'Lets the assistant look things up online.'),
    ('gpt.json', ('images_enabled',)): ('Send images', 'Lets you send pictures from the chat.'),
    ('gemini.json', ('tts_source',)): ('Voice', 'Local Mio voice is free. Provider voice uses your online account.'),
    ('gemini.json', ('provider_instruction',)): ('Personality', 'How this assistant talks and behaves.'),
    ('gemini.json', ('llm_model',)): ('Model', 'The model that writes the replies.'),
    ('gemini.json', ('web_search',)): ('Search the internet', 'Lets the assistant look things up online.'),
    ('gemini.json', ('images_enabled',)): ('Send images', 'Lets you send pictures from the chat.'),
    ('initiative-switches.json', ('Mio speaks first', 'enabled')): ('Mio speaks first', 'Mio starts talking after a silence.'),
    ('initiative-switches.json', ('Mio speaks first', 'daily_greeting_enabled')): ('Good morning', 'Mio says hello at the first wake of the day.'),
    # Voice capture
    ('voice-words.json', ('Wake',)): ('Words that wake up Mio', 'One per line, for example “Mio wake up”.'),
    ('voice-words.json', ('Switch', 'local_switch_phrases')): ('Words that switch to Mio', 'One per line, for example “switch to Mio”.'),
    ('voice-words.json', ('Switch', 'gpt_wake_phrases')): ('Words that switch to GPT', 'One per line, for example “switch to GPT”.'),
    ('voice-words.json', ('Switch', 'gemini_wake_phrases')): ('Words that switch to Gemini', 'One per line, for example “switch to Gemini”.'),
    # Mio's voice
    # Face recognition
    ('camera.json', ('snapshot_url',)): ('Camera image address', 'Given by your camera software.'),
    ('camera.json', ('recognition_url',)): ('Face recognition address', 'Given by your face recognition software.'),
    # Mio's memory
    ('memory-switches.json', ('Memory per model', 'enabled')): ('Mio’s memory', 'Mio remembers what you tell her.'),
    ('memory-switches.json', ('Memory per model', 'local_memory_enabled')): ('Memory of conversations with Mio', 'Mio keeps memories of your talks with her.'),
    ('memory-switches.json', ('Memory per model', 'gpt_memory_enabled')): ('GPT memory', 'GPT keeps memories of your talks with it.'),
    ('memory-switches.json', ('Memory per model', 'gemini_memory_enabled')): ('Gemini memory', 'Gemini keeps memories of your talks with it.'),
    ('settings.json', ('enabled',)): ('Daily journal', 'Mio keeps a diary of your conversations.'),
    ('memory-switches.json', ('Recent chat history', 'enabled')): ('Recent chat history', 'The latest messages are sent with each question, even after a restart.'),
    ('memory-switches.json', ('Conversations kept', 'chat_retention_months')): ('Conversations kept (months)', 'How many months of conversation Mio keeps. 2 minimum.'),
}

# Pages that show only some of their fields; the others stay in their files.
KEEP = {
    'conditions_prompt.json': {('child_avatar_id',)},
    'initiative-switches.json': {('Mio speaks first', 'enabled'), ('Mio speaks first', 'daily_greeting_enabled')},
    'memory-switches.json': {('Memory per model', key) for key in ('enabled', 'local_memory_enabled', 'gpt_memory_enabled', 'gemini_memory_enabled')}
                            | {('Recent chat history', 'enabled'), ('Conversations kept', 'chat_retention_months')},
    'settings.json': {('enabled',)},  # daily journal (MemoireVectorielle/Memoire long therme)
}

# Single fields hidden from an everyday page (the rest of the page stays).
HIDE = {
    'modules.json': {('speaker_recognition',)},  # always on with the microphone
    # Settings of an older kind of discussion, no longer used.
    'assistants-dialogue.json': {('Dialogue', 'show_intermediate_messages'), ('Dialogue', 'automatic_consultations')},
    'gpt.json': {('api_key_environment',)},
    'gemini.json': {('api_key_environment',)},
}

# Pages that show only these fields of their file. The rest is tuned for Mio: kept in the file, never shown.
SHOWN_ONLY = {
    'config/peripheriques_audio.json': {('vb_cable_gate_rms',), ('whisper_gate_rms',), ('vb_cable_gate_hold_ms',)},
}
# What "Restore default settings" leaves alone on a page. Texts, names and ticked people go back to the anonymous originals.
RESTORE_KEEP = {
    'online/gpt.json': {('enabled',), ('api_key_environment',)},
    'online/gemini.json': {('enabled',), ('api_key_environment',)},
}
RESTORE_ONLY = {
    **SHOWN_ONLY,
    # The engine, its address and its model are the user's choice: never switched back to LM Studio.
    'components/llm.json': {('temperature',), ('repeat_penalty',), ('context_length',), ('online_context_length',)},
    '+components/voice_engine.json': {('external_url',), ('external_health_url',), ('external_format',), ('external_model',),
                                      ('external_voice',), ('language_codes',)},
    '.views/voice-engine.json': {('Engine', 'french_engine'), ('Engine', 'english_engine'), ('Engine', 'japanese_engine'), ('Speed',)},
    'Memoire long therme/settings.json': {('enabled',)},
    '.views/initiative-switches.json': {('Mio speaks first', 'enabled'), ('Mio speaks first', 'daily_greeting_enabled')},
    '.views/microphone-setup.json': {('Audio', 'microphone_source'), ('Audio', 'microphone_name_prefix'), ('Audio', 'microphone_hostapi'),
                                     ('MicroBoost', 'launch_with_mio')},
}
# The people (with their voice recordings), their names and the memories are never erased by a button;
# the graphics cards have their own button.
NO_RESTORE = ('people', 'identity', 'memory-browser', 'graphics-cards')

# Red warnings attached to one precise field (page file name, key path).
FIELD_WARNINGS = {
    ('memory-switches.json', ('Recent chat history', 'enabled')):
        'Unticked: no old message is sent any more; after a restart, Mio remembers nothing of your last talks.',
}

FACE_WARNING = ('This part needs two other programs. Install and start your camera software and a face recognition server first, then enter their addresses here. Agent DVR must be set up in its own window (Open Agent DVR settings): add your camera and the people to recognize. You can also use Agent DVR to take their reference photos and set up the camera. Without this, face recognition does not work.')
ADVANCED_WARNING = 'Advanced settings. A wrong value can stop Mio from working: if in doubt, keep the original values.'


def plain(path, keys):
    """(name, sentence) for an everyday field, or None to keep the detailed text."""
    if Path(path).name == 'settings.json' and Path(path).parent.name != 'Memoire long therme':
        return None
    return SIMPLE.get((Path(path).name, tuple(keys)))


def hidden(path, keys):
    """True when this field stays in its file without being shown."""
    name, keys = Path(path).name, tuple(keys)
    if name == 'settings.json' and Path(path).parent.name != 'Memoire long therme':
        return False
    kept = KEEP.get(name)
    return (kept is not None and keys not in kept) or keys in HIDE.get(name, ())


def rule_name(path):
    return Path(path).parent.name + '/' + Path(path).name


def never_shown(path, keys):
    """True for a background field of a page that shows only a part of its file."""
    kept = SHOWN_ONLY.get(rule_name(path))
    return kept is not None and tuple(keys[:1]) not in kept


def can_restore(root, path):
    """True when this page has original values (personal pages have none)."""
    path = Path(path)
    if path.stem in NO_RESTORE:
        return False
    try:
        default_value(root, path)
    except (OSError, ValueError, KeyError):
        return False
    return True


def restored(path, current, default, advanced=False):
    """Original values for the settings of this page; everything else keeps its current value."""
    import copy
    if not isinstance(default, dict) or not isinstance(current, dict):
        return default

    def put(target, source, places):
        for place in places:
            a, b = target, source
            for key in place[:-1]:
                a, b = a.get(key, {}), b.get(key, {})
            if place[-1] in b:
                a[place[-1]] = copy.deepcopy(b[place[-1]])
        return target
    name = rule_name(path)
    only = RESTORE_ONLY.get('+' + name if advanced else name)
    if only:
        result = put(copy.deepcopy(current), default, only)
        if name == 'components/llm.json':  # the context values of this model only; the other models keep theirs
            for table in ('model_budgets', 'model_efforts'):
                (result.get(table) or {}).pop(str(current.get('engine')) + ':' + str(current.get('model')), None)
            if not result.get('model_efforts'):
                result.pop('model_efforts', None)
        return result
    result = copy.deepcopy(current)  # fields unknown to the original file stay
    result.update(copy.deepcopy(default))
    if name in ('online/gpt.json', 'online/gemini.json'):
        result.pop('model_efforts', None)  # back to automatic
    return put(result, current, RESTORE_KEEP.get(name, ()))


def default_file(root, source):
    """Original value of a settings file, as shipped with the app (settings/defaults/...)."""
    source = Path(source).resolve()
    place = source.relative_to(Path(root).resolve())
    if place.parent.as_posix() == 'MainApp/prompt':  # personality texts are stored by role, whatever their file name
        from context_counter import prompt_file
        role = next((role for role in ('Common', 'Child', 'Adult') if prompt_file(role) == place.stem), 'Normal')
        place = place.with_name(role + place.suffix)
    original = Path(root) / 'settings/defaults' / place
    from i18n import language
    translated = original.with_name(f'{original.stem}.{language()}{original.suffix}')
    return translated if translated.is_file() else original


def default_value(root, path):
    """Original value of a page (a file, or a view gathering several files)."""
    import json
    from settings_pages import VIEWS, projected_read

    def read_default(source):
        location = default_file(root, source)
        if not location.is_file():
            raise ValueError('No default settings are stored for this page.')
        text = location.read_text(encoding='utf-8-sig')
        return json.loads(text) if location.suffix == '.json' else text
    path = Path(path)
    value = projected_read(path, read_default) if path.resolve() in VIEWS else read_default(path)
    if path.name == 'conditions_prompt.json':
        from i18n import tr
        value['woman_mode']['display_name'] = tr(value['woman_mode']['display_name'])
    return value
