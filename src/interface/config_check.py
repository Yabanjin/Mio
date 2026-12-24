"""Finds settings that would stop Mio from working, says which one and why, and helps to correct it.

Used before Mio starts. A technical setting can get its original value back in one click: only the wrong value
changes, and the former file is kept in settings/.backups. A personal one (people, texts, engine) is never
replaced: its page is opened instead.
"""
import importlib.util
import json
import logging
import shutil
import sys
from datetime import datetime
from pathlib import Path

from settings_store import ROOT, validate

for folder in ('MainApp', 'LM Studio', 'MemoireVectorielle'):
    if str(ROOT / folder) not in sys.path:
        sys.path.append(str(ROOT / folder))


def from_file(relative):
    spec = importlib.util.spec_from_file_location('config_check_' + Path(relative).stem, ROOT / relative)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def read_json(name):
    return json.loads((ROOT / name).read_text(encoding='utf-8-sig'))


def commands(folder):
    """Sentences of a voice command list, as the engine reads them."""
    text = (ROOT / 'MainApp/trigger' / folder / 'phrases.txt').read_text(encoding='utf-8-sig')
    return [line.split('#', 1)[0].strip() for line in text.splitlines() if line.split('#', 1)[0].strip()]


def runtime(value):
    from reglages_audio import runtime as check
    check(value)


def whisper(value):
    from reglages_audio import whisper as check
    check(value)


def vosk(value):
    from reglages_audio import vosk as check
    check(value)


def microphone(value):
    from reglages_audio import validate_audio
    validate_audio(value)


def engine(value):
    from local_engine import validate as check
    if str(value.get('model', '')).strip():  # no model yet: Mio starts and says it in the chat
        check(value)


def voice(value):
    from voice_routing import validate as check
    check(value)


def modes(value):
    from mode_people import validate as check
    check(value)


def recall(value):
    from reranker_config import validate as check
    check(value)


def memory(value):
    from_file('MemoireVectorielle/memory_settings_validation.py').validate_client(value)


def search(value):
    from_file('MemoireVectorielle/memory_settings_validation.py').validate_server(value)


def journal(value):
    from_file('MemoireVectorielle/long_term_memory.py').validate(value)


def speeds(value):
    if any(type(value.get(key)) not in (int, float) or not 0.5 <= value[key] <= 2 for key in ('French', 'English', 'Japanese')):
        raise ValueError('Voice speed: enter a number from 0.5 to 2.')


def people(value):
    from recognition_config import validate as check
    check(value)


def names(value):
    from identity_settings import validate as check
    check(value)


def provider(value):
    from online_routing import validate_provider
    validate_provider(value)


def routing(value):
    from online_routing import validate_routing
    others = [phrase for folder in ('mise_en_sommeil', 'couper_la_parole', 'interrompre_mode_femme', 'fin_mode_enfant')
              for phrase in commands(folder)]
    validate_routing(value, (*commands('wake_up'), *others))


def filters(value):
    from stt_hallucinations import validate as check
    check(value)


def assistants(value):
    """At least one assistant must be able to answer."""
    from module_settings import validate_modules
    validate_modules({'local_llm_enabled': True, **value})
    if not value.get('local_llm_enabled', True) and not any(read_json(f'settings/online/{name}.json').get('enabled') for name in ('gpt', 'gemini')):
        raise ValueError('No assistant is on: turn on Mio, GPT or Gemini.')


def nothing(value):
    pass


HARDWARE = ('gpu_uuid', 'device')
# file -> (name shown, check, fields a repair touches last; None = personal or chosen by the user: its page must be corrected)
FILES = {
    'settings/modules.json': ('Modules', assistants, None),
    'MainApp/config/fonctionnement.json': ('Listening and speaking', runtime, ()),
    'MainApp/config/peripheriques_audio.json': ('Microphone', microphone, ('microphone_source', 'microphone_name_prefix')),
    'MainApp/config/memoire_vectorielle.json': ('Memory', memory, ('enabled', 'local_memory_enabled', 'gpt_memory_enabled', 'gemini_memory_enabled')),
    'MainApp/config/contexte_reconnaissance.json': ('People', people, None),
    'settings/components/identity.json': ('Names — spelling and pronunciation', names, None),
    'MainApp/config/conditions_prompt.json': ('Family modes', modes, None),
    'MainApp/config/stt_hallucinations.json': ('Invented sentences to ignore', filters, None),
    'settings/online/routing.json': ('Voice commands', routing, None),
    'settings/online/gpt.json': ('GPT — connection, voice and personality', provider, None),
    'settings/online/gemini.json': ('Gemini — connection, voice and personality', provider, None),
    'MainApp/config/llm_generation.json': ('Language model', nothing, ()),
    'MemoireVectorielle/config.json': ('Memory', search, HARDWARE),
    'MemoireVectorielle/Memoire long therme/settings.json': ('Daily journal', journal, ('enabled',)),
    'MemoryReranker/config.json': ('Memory', recall, HARDWARE),
    'Whisper Turbo/config.json': ('Transcription', whisper, HARDWARE),
    'VoskServer/seuils.json': ('Voice commands', vosk, ()),
    'SileroVAD/execution.json': ('Speech detection', nothing, HARDWARE),
    'Speechbrain/execution.json': ('Speaker recognition', nothing, HARDWARE),
    'MeloTTS/config/execution.json': ('Mio’s voice', nothing, HARDWARE),
    'MeloTTS/config/vitesse.json': ('Voice speed', speeds, ()),
    'settings/components/voice_engine.json': ('Voice engine', voice, ()),
    'settings/components/llm.json': ('Language model', engine, None),
    'settings/components/logging.json': ('Logs', nothing, ()),
    'settings/components/initiative.json': ('Initiative', nothing, ('enabled', 'daily_greeting_enabled')),
}
# file -> page where the user corrects it (menu category, page file)
PAGES = {
    'settings/modules.json': ('General', 'modules.json'),
    'MainApp/config/contexte_reconnaissance.json': ('General', 'people.json'),
    'settings/components/identity.json': ('General', 'identity.json'),
    'MainApp/config/conditions_prompt.json': ('General', 'conditions_prompt.json'),
    'settings/components/llm.json': ('LLM', 'llm.json'),
    'settings/online/gpt.json': ('LLM', 'gpt.json'),
    'settings/online/gemini.json': ('LLM', 'gemini.json'),
    'settings/online/routing.json': ('Voice capture', 'voice-words.json'),
    'MainApp/config/stt_hallucinations.json': ('Voice capture', 'stt_hallucinations.json'),
    'MainApp/config/peripheriques_audio.json': ('Voice capture', 'microphone-setup.json'),
    'MeloTTS/config/vitesse.json': ("Mio's voice", 'voice-engine.json'),
    'settings/components/voice_engine.json': ('Advanced', 'voice_engine.json'),
    'MainApp/config/memoire_vectorielle.json': ("Mio's memory", 'memory-switches.json'),
}
# Texts the engine refuses when empty: (name shown, page)
TEXTS = {
    'MainApp/trigger/wake_up/phrases.txt': ('Words that wake up Mio', ('Voice capture', 'voice-words.json')),
    'MainApp/trigger/mise_en_sommeil/phrases.txt': ('Voice commands — Sleep', ('Voice capture', 'mise_en_sommeil')),
    'MainApp/trigger/couper_la_parole/phrases.txt': ('Voice commands — Interrupt Mio', ('Voice capture', 'couper_la_parole')),
    'MainApp/trigger/fin_mode_enfant/phrases.txt': ('Voice commands — End child mode', ('Voice capture', 'fin_mode_enfant')),
    'MainApp/trigger/interrompre_mode_femme/phrases.txt': ('Voice commands', ('Voice capture', 'interrompre_mode_femme')),
}


def defaults(name):
    return json.loads((ROOT / 'settings/defaults' / name).read_text(encoding='utf-8-sig'))


def reason(name, value):
    """Why these settings cannot be used, or None."""
    _title, check, keep = FILES[name]
    if not isinstance(value, dict):
        return 'file damaged'
    try:
        if keep is not None:
            # Same fields and same kinds of values as the original; lists and groups belong to the user.
            validate(value, {key: None if isinstance(item, (dict, list)) else item for key, item in defaults(name).items()})
        check(value)
    except (ValueError, TypeError, KeyError, AttributeError, OSError) as error:
        return str(error) or type(error).__name__
    return None


def problem(name):
    path = ROOT / name
    if not path.is_file():
        return 'file missing'
    try:
        return reason(name, json.loads(path.read_text(encoding='utf-8-sig')))
    except (OSError, ValueError):
        return 'file damaged'


def problems():
    """[(file, name shown, reason, repairable, page or None)] of everything that would stop Mio."""
    found = []
    for name, (title, _check, keep) in FILES.items():
        why = problem(name)
        if why:
            found.append((name, title, why, keep is not None and (ROOT / 'settings/defaults' / name).is_file(), PAGES.get(name)))
    from settings_pages import personality_files
    texts = dict(TEXTS)
    for title, path in personality_files(ROOT):
        texts[path.relative_to(ROOT).as_posix()] = (title, ('LLM', 'personality'))
    for name, (title, page) in texts.items():
        try:
            lines = (ROOT / name).read_text(encoding='utf-8-sig').splitlines()
            empty = not any(line.split('#', 1)[0].strip() if 'trigger' in name else line.strip() for line in lines)
        except OSError:
            empty = True
        if empty:
            found.append((name, title, 'this text is empty', False, page))
    return found


def repaired(name, value):
    """Same settings with the fewest original values put back: a single bad setting never resets the others."""
    original, keep = defaults(name), FILES[name][2] or ()
    if not isinstance(value, dict):
        return original
    result = dict(value)
    for key, item in original.items():  # missing fields, and text where a number is expected
        simple = not isinstance(item, (dict, list)) and item is not None
        number = type(item) in (int, float) and type(result.get(key)) in (int, float)
        if key not in result or (simple and not number and type(result[key]) is not type(item)):
            result[key] = item
    changed = [key for key in original if result[key] != original[key]]
    changed.sort(key=lambda key: key in keep)
    for key in changed:
        if reason(name, result) is None:
            return result
        if reason(name, dict(result, **{key: original[key]})) is None:
            return dict(result, **{key: original[key]})
    for key in changed:  # several bad values: one after the other
        if reason(name, result) is None:
            return result
        message = reason(name, result)
        if reason(name, dict(result, **{key: original[key]})) != message:
            result[key] = original[key]
    return result if reason(name, result) is None else dict(original, **{key: value[key] for key in keep if key in value})


def repair(name):
    """Puts back the original value of the bad settings; the former file goes to settings/.backups."""
    path, value = ROOT / name, None
    if path.is_file():
        copy_path = ROOT / 'settings/.backups' / datetime.now().strftime('%Y%m%d_%H%M%S') / name
        copy_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, copy_path)
        try:
            value = json.loads(path.read_text(encoding='utf-8-sig'))
        except ValueError:
            pass  # unreadable file: original values only
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(repaired(name, value), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def voice_warning():
    """Mio starts, but would not answer by voice: nobody she could recognize. None when all is well."""
    try:
        if not read_json('settings/modules.json').get('voice_input', True):
            return None
        profiles = [row for row in read_json('Speechbrain/profiles.json')['profiles'] if row.get('role') != 'assistant' and row.get('authorized')]
    except (OSError, ValueError, KeyError):
        return None
    usable = False
    for row in profiles:
        for sample in row.get('reference_files', []):
            path = Path(sample)
            if (path if path.is_absolute() else ROOT / 'Speechbrain' / path).is_file():
                usable = True
    return None if usable else 'Nobody has a voice recording yet. Mio answers only the voices she knows: add a recording of your voice, or write to her with the keyboard.'


def confirm_start(parent, open_page=lambda section, page: None):
    """True when Mio can start. Otherwise says what is wrong and why, and offers to correct it."""
    from startup_help import ask
    from i18n import tr
    while True:
        found = problems()
        if not found:
            break
        for name, _title, why, _repairable, _page in found:
            logging.warning('Configuration error in %s: %s', name, why)
        listed = '\n'.join('• ' + tr(title) + ' — ' + tr(why) for _name, title, why, _repairable, _page in found)
        repairable = [row for row in found if row[3]]
        pages = [row for row in found if row[4]]
        buttons = ((('repair', 'Put the original value back'),) if repairable else ()) \
            + ((('page', 'Open the page to correct it'),) if pages else ())
        text = tr('Mio cannot start: a setting is not valid.') + '\n\n' + listed
        if repairable:
            text += '\n\n' + tr('“Put the original value back” changes only the wrong setting; everything else stays as you set it.')
        answer = ask(parent, 'Configuration error', text, '', buttons)
        if answer == 'repair':
            for name, *_rest in repairable:
                repair(name)
            continue  # checked again: the remaining errors, if any, are shown
        if answer == 'page':
            # A personal page first: the others can be repaired in one click.
            open_page(*next((row for row in pages if not row[3]), pages[0])[4])
        return False
    warning = voice_warning()
    if warning and ask(parent, 'Mio will not hear you', tr(warning), '', (('start', 'Start anyway'), ('page', 'Open the People page'))) == 'page':
        open_page('General', 'people.json')
        return False
    return True
