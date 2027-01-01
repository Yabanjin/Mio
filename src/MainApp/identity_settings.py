"""Editable identity data shared by chat, recognition and memory."""
import json
import re
import copy
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / 'settings/components/identity.json'


# Prompt file names: English in Mio Chat App, French in older installations; the existing one is used.
PROMPT_NAMES = {'Common': ('Common', 'Commun'), 'Child': ('Child', 'Enfant'), 'Adult': ('Adult', 'Femme')}


PROMPT_DIR = ROOT / 'MainApp/prompt'
CONDITIONS = ROOT / 'MainApp/config/conditions_prompt.json'


def mode_name():
    """Editable name of the second mode (General › Family modes); its personality file carries this name."""
    try:
        return json.loads(CONDITIONS.read_text(encoding='utf-8-sig'))['woman_mode']['display_name'].strip()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ''  # damaged settings are reported and repaired elsewhere


def prompt_file(role):
    """Name (without .txt) of the prompt file for a role: Common, Child or Adult.
    Adult follows the editable mode name; older installations keep Adult.txt or Femme.txt."""
    first = mode_name() if role == 'Adult' else None
    for name in ((first,) if first else ()) + PROMPT_NAMES[role]:
        if (PROMPT_DIR / (name + '.txt')).is_file():
            return name
    return first or PROMPT_NAMES[role][0]


def follow_mode_name(new):
    """Rename the second mode's personality file after its new name; refuse instead of overwriting.
    Returns an undo function, called if saving the mode settings fails."""
    old = prompt_file('Adult')
    new = new.strip()
    source, target = PROMPT_DIR / (old + '.txt'), PROMPT_DIR / (new + '.txt')
    if new == old or not source.is_file():
        return lambda: None
    taken = {PRIMARY_MODE, *PROMPT_NAMES['Common'], *PROMPT_NAMES['Child']}
    if new.casefold() in {name.casefold() for name in taken}:
        raise ValueError('Mode name: “' + new + '” is already used by another personality text. Choose another name.')
    if target.exists() and new.casefold() != old.casefold():
        raise ValueError('Mode name: a personality file named “' + new + '.txt” already exists. Choose another name.')
    if new.casefold() == old.casefold():  # only the capitals change: Windows needs a step through another name
        step = source.with_name(source.stem + '.renaming')
        source.rename(step)
        step.rename(target)
    else:
        source.rename(target)
    return lambda: target.rename(source)


def assistant_name_limit():
    return json.loads((ROOT/'MainApp/config/context_allocations.json').read_text(encoding='utf-8-sig'))['local']['assistant_name_tokens']


def assistant_name(value=None):
    data = IDENTITY if value is None else value
    return data.get('assistant_name', 'Mio')


def render_persona(text, value=None, *, spoken=False):
    """Render the local character name, never technical identifiers or stored chat."""
    name = assistant_name(value)
    if name == 'Mio':
        return text.replace('{assistant_name}', 'ミイオ' if spoken else name)
    pattern = re.escape(name) + r'|(?<!\w)Mio(?!\w)|ミイオ|ミオ'
    rendered = re.sub(pattern, lambda match: name, text, flags=re.I)
    return rendered.replace('{assistant_name}', name)


def render_persona_data(value, *, spoken=False):
    """Render text values only; dictionary keys and provider identifiers stay stable."""
    if isinstance(value, str):
        return render_persona(value, spoken=spoken)
    if isinstance(value, list):
        return [render_persona_data(v, spoken=spoken) for v in value]
    if isinstance(value, dict):
        return {k: render_persona_data(v, spoken=spoken) for k, v in value.items()}
    return value


def validate(value):
    if not isinstance(value, dict):
        raise ValueError('The identity must be a JSON object.')
    name = value.get('assistant_name', 'Mio')
    if not isinstance(name, str) or not name.strip() or name != name.strip():
        raise ValueError('Assistant’s name: enter a name, without spaces at either end.')
    if any(ord(c) < 32 or c in '<>{}[]' for c in name):
        raise ValueError('Assistant’s name: no tags and no line breaks.')
    used = (len(name.encode('utf-8')) + 1) // 2
    if used > assistant_name_limit():
        raise ValueError(('Assistant’s name: ' + str(used) + ' / ' + str(assistant_name_limit()) + ' tokens. Shorten the name.'))
    for key in ('user_name', 'primary_profile_key'):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ValueError((str(key) + ': text required.'))
    key = value['primary_profile_key']
    if any(key in names for names in PROMPT_NAMES.values()) or key.casefold() == mode_name().casefold():
        raise ValueError('The main profile key must differ from the other profiles and from the shared rules.')
    if Path(key).name != key or '/' in key or '\\' in key or not (ROOT/'MainApp/prompt'/ (key + '.txt')).is_file():
        raise ValueError('The main profile key must match an existing personality file.')
    for key in ('display_aliases', 'chat_labels', 'reply_name_replacements', 'memory_entity_aliases'):
        if not isinstance(value.get(key), dict) or any(not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v.strip() for k, v in value[key].items()):
            raise ValueError((str(key) + ': each pair needs text on both sides.'))
        if len({name.casefold() for name in value[key]}) != len(value[key]):
            raise ValueError((str(key) + ': the same word appears twice on the left (capitals do not count).'))
        if key in ('display_aliases', 'memory_entity_aliases') and any(name != name.strip().casefold() for name in value[key]):
            raise ValueError((str(key) + ': words on the left must be in lower case, without spaces at either end.'))
    if not isinstance(value.get('principal_names'), list) or any(not isinstance(name, str) or not name.strip() for name in value['principal_names']):
        raise ValueError('Spellings of the main user’s name: enter valid names only.')
    return value


def load():
    return validate(json.loads(CONFIG.read_text(encoding='utf-8-sig')))


IDENTITY = load()
PRIMARY_MODE = IDENTITY['primary_profile_key']


def refresh(value):
    """Update live UI references after a validated save; engine reloads separately."""
    global PRIMARY_MODE
    validate(value)
    value = copy.deepcopy(value)
    IDENTITY.clear()
    IDENTITY.update(value)
    PRIMARY_MODE = value['primary_profile_key']


def person_aliases():
    """Spelling in lower case -> name of the person card (General > People), read again when the cards change."""
    path = ROOT / 'MainApp/config/contexte_reconnaissance.json'
    stamp = path.stat().st_mtime_ns
    if _people.get('stamp') != stamp:
        _people.update(stamp=stamp, aliases=json.loads(path.read_text(encoding='utf-8-sig')).get('aliases', {}))
    return _people['aliases']


_people = {}


def is_main_user(*names):
    main = {name.casefold() for name in (IDENTITY['user_name'], *IDENTITY['principal_names'])}
    return any(name.casefold() in main for name in names)


def chat_name(name, aliases=None):
    """Recognized name -> name of its person card. The main user keeps the spelling chosen for the chat."""
    card = (person_aliases() if aliases is None else aliases).get(name.casefold(), name)
    if is_main_user(name, card):
        own = IDENTITY['display_aliases']
        return own.get(IDENTITY['user_name'].casefold()) or own.get(name.casefold()) or card
    return card


def display_name(name):
    """Name written in the window: always the one of the person card, or of the main user."""
    if name == 'Mio':
        return assistant_name()
    card = person_aliases().get(name.casefold(), name)
    return IDENTITY['user_name'] if is_main_user(name, card) else IDENTITY['chat_labels'].get(name, card)


def known_names():
    context = json.loads((ROOT/'MainApp/config/contexte_reconnaissance.json').read_text(encoding='utf-8-sig'))
    return list(dict.fromkeys([IDENTITY['user_name'], assistant_name(), 'Mio', 'ミオ', *IDENTITY['principal_names'],
                              *context.get('aliases', {}).keys(), *context.get('aliases', {}).values(),
                              *context.get('self_voice_names', [])]))


def normalize_names(text):
    replacements = IDENTITY['reply_name_replacements']
    if not replacements:
        return text
    lookup = {key.casefold(): value for key, value in replacements.items()}
    patterns = [r'(?<!\w)' + re.escape(name) + r'(?!\w)' if name.isascii() else re.escape(name)
                for name in sorted(replacements, key=len, reverse=True)]
    return re.sub('|'.join(patterns), lambda match: lookup[match.group().casefold()], text, flags=re.I)


def validate_assistant_context(value):
    """Refuse a renamed persona that would overflow an existing editable block."""
    validate(value)
    from context_counter import prompt_limits
    from context_budget import estimate
    from memory_profile import render
    from reranker_config import load as recall_limits
    common = ''
    modes = []
    for mode, maximum in prompt_limits().items():
        text = render_persona((ROOT/'MainApp/prompt'/(mode+'.txt')).read_text(encoding='utf-8-sig').strip(), value)
        used = estimate(text)
        if used > maximum:
            raise ValueError(('Assistant’s name: personality ' + str(mode) + ', ' + str(used) + ' / ' + str(maximum) + ' tokens once the name is filled in. Shorten the name or the text.'))
        if mode == prompt_file('Common'):
            common = text
        else:
            modes.append((mode, text))
    maximum = json.loads((ROOT/'MainApp/config/context_allocations.json').read_text(encoding='utf-8-sig'))['local']['prompt_max_tokens']
    for mode, text in modes:
        used = estimate(common+'\n\n'+text)
        if used > maximum:
            raise ValueError(f'Assistant’s name: shared rules + {mode}, {used} / {maximum} tokens.')
    used = estimate(render(identity=value))
    maximum = recall_limits()['profile_tokens']
    if used > maximum:
        raise ValueError(('Assistant’s name: memory profile, ' + str(used) + ' / ' + str(maximum) + ' tokens. Shorten the name or the profile.'))
    return value
