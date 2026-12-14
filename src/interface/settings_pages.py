"""Settings pages shown in the Settings window.

Each page is either a settings file edited directly, or a "view": one page
that gathers selected fields from one or more files (see ``projected_read``
and ``projected_write``). Every value keeps a single home file, so a setting is
never duplicated.

Layout (one menu entry per category): everyday settings first, technical
settings grouped under "Advanced". Only four external connections are shown:
microphone, camera, language models and voice synthesis. Internal services
(transcription, voice, memory, voice changer) use fixed local addresses.
"""
from pathlib import Path
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'MainApp'))
from identity_settings import PRIMARY_MODE

VIEWS = {}
SECTIONS = ('General', 'LLM', 'Voice capture', "Mio's voice", 'Face recognition', "Mio's memory", 'Advanced')

# Voice command phrase lists (MainApp/trigger) and their names in the menu.
VOICE_COMMANDS = {'mise_en_sommeil': 'Sleep', 'couper_la_parole': 'Interrupt Mio',
                  'fin_mode_enfant': 'End child mode', 'interrompre_mode_femme': None,  # named after the mode, see below
                 
                  'mots_a_retirer.txt': 'Words removed after a wake word'}
# Personality texts (MainApp/prompt), in the order and words shown to the user.
PERSONALITIES = (('main', 'How Mio talks to you (main profile)'),
                 ('Common', 'Rules shared by every profile'),
                 ('Child', 'When a child is present'),
                 ('Adult', 'While the “{mode}” mode is active'))


def personality_files(root):
    """(title, path) of each personality text, main profile first."""
    from context_counter import prompt_file  # English or older French file names, whichever exists
    folder = root / 'MainApp/prompt'
    names = {key: PRIMARY_MODE if key == 'main' else prompt_file(key) for key, _ in PERSONALITIES}
    from explanations import mode_name
    return [(title.replace('{mode}', mode_name()), folder / (names[key] + '.txt')) for key, title in PERSONALITIES if (folder / (names[key] + '.txt')).is_file()]
KNOWLEDGE = (('Mio — identity', 'MemoireVectorielle/identite_mio.json'), ('Mio — family', 'MemoireVectorielle/famille_connue.json'),
             ('GPT — identity', 'MemoireVectorielle/identite_gpt.json'), ('GPT — family', 'MemoireVectorielle/famille_gpt.json'),
             ('Gemini — identity', 'MemoireVectorielle/identite_gemini.json'), ('Gemini — family', 'MemoireVectorielle/famille_gemini.json'),
             ('Mio and Gemini — shared profile', 'settings/online/mio_gemini_profile.json'))
SWITCHES = {'enabled', 'remember_exchanges', 'allow_mio_to_gemini', 'allow_gemini_to_mio', 'show_intermediate_messages',
            'automatic_consultations', 'allow_mio_consultations', 'allow_gemini_consultations', 'allow_gpt_consultations'}


def catalog(root, section, application):
    """Pages of one menu category, as (title, path) pairs, in display order."""
    entries = []

    def add(title, relative):
        path = root / relative
        if path.is_file():
            entries.append((title, path))

    def view(title, slug, groups):
        """One page gathering fields: groups are (group title, file, selector).

        A selector is a function of the key (fields kept), a tuple of keys
        (one nested value), or () for the whole file.
        """
        groups = [(label, root / source, selector) for label, source, selector in groups if (root / source).is_file()]
        if not groups:
            return
        path = root / 'settings/.views' / (slug + '.json')
        VIEWS[path.resolve()] = groups
        entries.append((title, path))

    def people_view():
        path = root / 'settings/.views/people.json'
        VIEWS[path.resolve()] = [(label, root / source, ()) for label, source in [
            ('Identity', 'settings/components/identity.json'), ('People', 'MainApp/config/contexte_reconnaissance.json'),
            ('Voices', 'Speechbrain/profiles.json')]]
        return path

    if section == 'General':
        # Interface language: small EN / FR selector in the menu bar, after Advanced.
        add('Modules', 'settings/modules.json')
        view('Online assistants (GPT, Gemini)', 'assistants-enabled', [
            ('GPT', 'settings/online/gpt.json', lambda k: k == 'enabled'),
            ('Gemini', 'settings/online/gemini.json', lambda k: k == 'enabled')])
        entries.append(('People', people_view()))
        add('Family modes (child, adult) and child-safe outfit', 'MainApp/config/conditions_prompt.json')
        add('Names — spelling and pronunciation', 'settings/components/identity.json')
    # Pages shared by an everyday category and the Advanced tab (same file, so the same validation).
    initiative_switches = ('enabled', 'injection_enabled', 'daily_greeting_enabled')

    def initiative_on_off(title):
        view(title, 'initiative-switches', [
            ('Mio speaks first', 'settings/components/initiative.json', lambda k: k in initiative_switches)])

    def microphone(title):
        view(title, 'microphone-setup', [
            ('Audio', 'MainApp/config/peripheriques_audio.json', lambda k: True),
            ('MicroBoost', 'settings/components/startup.json', ('programs', 'microphone_utility'))])

    def memory_switches(title):
        view(title, 'memory-switches', [
            ('Memory per model', 'MainApp/config/memoire_vectorielle.json', lambda k: k == 'enabled' or k.endswith('_memory_enabled')),
            ('Dialogue between Mio, Gemini and GPT', 'settings/online/mio_gemini_bridge.json', lambda k: k in SWITCHES),
            # Recent chat history: one switch. Mio's size is on her model page; GPT and Gemini stay light on purpose.
            ('Recent chat history', 'settings/components/chat_history.json', lambda k: k == 'enabled'),
            ('Conversations kept', 'settings/components/logging.json', lambda k: k == 'chat_retention_months')])

    if section == 'LLM':
        add('Mio — language model and API key', 'settings/components/llm.json')
        add('GPT — connection, voice and prompt', 'settings/online/gpt.json')
        add('Gemini — connection, voice and prompt', 'settings/online/gemini.json')
        # One page for every personality text; the page itself offers the profile choice.
        add('Personality', 'MainApp/prompt/' + PRIMARY_MODE + '.txt')
        initiative_on_off('Initiative — on or off')
        view('Discussions between Mio, GPT and Gemini', 'assistants-dialogue', [
            ('Dialogue', 'settings/online/mio_gemini_bridge.json', lambda k: k in SWITCHES)])
        # Date and time: given discreetly at every turn (no keyword list); nothing to set here.
    elif section == 'Voice capture':
        microphone('Microphone')
        add('Microphone — background noise', 'MainApp/config/peripheriques_audio.json')
        # Wake and switch words do the same two things (wake the assistant they name, or switch to it): one page.
        view('Voice commands — wake up and switch (Mio, GPT, Gemini)', 'voice-words', [
            ('Wake', 'MainApp/trigger/wake_up/phrases.txt', ()), ('Switch', 'settings/online/routing.json', ())])
        trigger = root / 'MainApp/trigger'
        from explanations import mode_name
        for name, title in VOICE_COMMANDS.items():
            title = title or 'End of the mode: ' + mode_name()
            path = trigger / name
            files = [path] if path.is_file() else sorted(path.glob('*.txt')) if path.is_dir() else []
            entries.extend(('Voice commands — ' + title, file) for file in files)
        add('Invented sentences to ignore', 'MainApp/config/stt_hallucinations.json')
    elif section == "Mio's voice":
        view('Voice engine and speed per language', 'voice-engine', [
            ('Engine', 'settings/components/voice_engine.json', ()), ('Speed', 'MeloTTS/config/vitesse.json', ())])
        add('Voice changer (RVC) — voice of each assistant', 'settings/online/rvc_voices.json')
    elif section == 'Face recognition':
        add('Camera and face service', 'settings/components/camera.json')
        add('Insta360 camera', 'settings/components/insta360_window.json')
    elif section == "Mio's memory":
        memory_switches('Memory switches')
        add('Long-term memory (daily journal)', 'MemoireVectorielle/Memoire long therme/settings.json')
        view('What each assistant knows', 'assistant-knowledge', [(label, source, ()) for label, source in KNOWLEDGE])
        entries.append(('Browse and correct memories', root / 'settings/.views/memory-browser.view'))
    elif section == 'Advanced':
        # Hardware only: everything Mio needs to run well is tuned already, kept in its files and never shown.
        services = ('Whisper Turbo/config.json', 'MeloTTS/config/execution.json', 'Speechbrain/execution.json',
                    'SileroVAD/execution.json', 'MemoireVectorielle/config.json')
        view('Graphics cards', 'graphics-cards', [
            ('Language model', 'settings/components/llm.json', lambda k: k in ('gpu', 'cuda_visible_devices')),
            *((source.split('/')[0], source, lambda k: k == 'gpu_uuid') for source in services),
            ('Memory recall', 'MemoryReranker/config.json', lambda k: k in ('gpu_uuid', 'device'))])
        add('External voice server', 'settings/components/voice_engine.json')
    return entries

def projected_read(path, read):
    result = {}
    for label, source, selector in VIEWS[path.resolve()]:
        data = read(source)
        if source.suffix == '.txt':  # command list: one phrase per line, # starts a comment
            result[label] = [line.split('#', 1)[0].strip() for line in data.splitlines() if line.split('#', 1)[0].strip()]
        elif isinstance(selector, tuple):
            for key in selector:
                data = data[key]
            result[label] = data
        else:
            result[label] = {key: value for key, value in data.items() if selector(key)}
    return result

def renamed_people(old, new):
    """{former card name: new one} for the cards renamed on the People page (the former name stays a spelling of the card)."""
    def cards(value):
        return {*value.get('aliases', {}).values(), *value.get('person_texts', {}), *value.get('person_birth_dates', {})}
    before, after = cards(old), cards(new)
    found = {name: new.get('aliases', {}).get(name.casefold()) for name in before - after}
    return {name: target for name, target in found.items() if target and target not in before}


def follow_renamed_people(root, value, read, write):
    """A renamed card keeps its family mode ticks, its memories and, for the main user, the name shown in the chat."""
    old = read(root / 'MainApp/config/contexte_reconnaissance.json')
    renamed, identity = renamed_people(old, value['People']), value['Identity']
    if not renamed:
        return
    for name, target in renamed.items():
        keys = identity['memory_entity_aliases']
        keys.setdefault(target.casefold(), keys.get(name.casefold(), name.casefold()))
        if name.casefold() in {item.casefold() for item in (identity['user_name'], *identity['principal_names'])}:
            if identity['user_name'].casefold() == name.casefold():  # no separate name was chosen for the chat
                spellings = {key for key, card in old.get('aliases', {}).items() if card == name} | {name.casefold()}
                identity['user_name'] = target
                identity['display_aliases'] = {key: shown for key, shown in identity['display_aliases'].items() if key not in spellings}
                identity['chat_labels'] = {key: shown for key, shown in identity['chat_labels'].items() if key.casefold() not in spellings}
            identity['principal_names'] = list(dict.fromkeys([*identity['principal_names'], target]))
    path = root / 'MainApp/config/conditions_prompt.json'
    modes = read(path)
    for key in ('child_mode', 'woman_mode'):
        modes[key]['people'] = {renamed.get(name, name): ticks for name, ticks in modes[key]['people'].items()}
    write(path, modes)


def projected_write(path, value, read, write):
    if path.stem == 'people':
        follow_renamed_people(next(source for label, source, _ in VIEWS[path.resolve()] if label == 'People').parents[2], value, read, write)
    for label, source, selector in VIEWS[path.resolve()]:
        data = read(source)
        if source.suffix == '.txt':
            comments = [line for line in data.splitlines() if line.lstrip().startswith('#')]
            write(source, '\n'.join([*comments, *value[label]]))
            continue
        if selector == ():
            if path.stem == 'people' and label == 'Voices':
                current = {p['name']: p for p in data['profiles']}
                profiles = []
                for profile in value[label]['profiles']:
                    old = current.get(profile['name'])
                    if old is not None:
                        updated = dict(old)
                        if old['role'] != 'assistant':
                            updated['reference_files'] = profile['reference_files']
                            if profile.get('match_threshold') is None:
                                updated.pop('match_threshold', None)
                            else:
                                updated['match_threshold'] = profile['match_threshold']
                        profiles.append(updated)
                    else:
                        profiles.append(profile)
                data['profiles'] = profiles
                write(source, data)
            elif path.stem == 'people' and label == 'People':
                for key in ('aliases', 'person_texts', 'person_birth_dates'):
                    if key in value[label]:
                        data[key] = value[label][key]
                write(source, data)
            else:
                write(source, value[label])
            continue
        if isinstance(selector, tuple):
            target = data
            for key in selector[:-1]:
                target = target[key]
            target[selector[-1]] = value[label]
        else:
            allowed = {key for key in data if selector(key)}
            if set(value[label]) != allowed:
                raise ValueError('Keep the existing fields in this settings page.')
            data.update(value[label])
        write(source, data)
