"""Original texts that follow the interface language, both ways: wake, stop and sleep words, personalities, sentences Mio says.

Only what the user never changed is replaced. The commands of the PC do the same by themselves (PcCommands/pc_commands.py).
"""
import json
import logging

import settings_store
from i18n import LANGUAGES


def _variant(original, code):
    """Original file in this language, or the English one."""
    translated = original.with_name(f'{original.stem}.{code}{original.suffix}')
    return translated if translated.is_file() else original


def _used(root, place):
    """File in use for this original: a personality text may have another name."""
    if place.parent.as_posix() == 'MainApp/prompt' and place.stem in ('Common', 'Child', 'Adult', 'Normal'):
        from context_counter import prompt_file
        from identity_settings import PRIMARY_MODE
        place = place.with_name((PRIMARY_MODE if place.stem == 'Normal' else prompt_file(place.stem)) + place.suffix)
    return root / place


def _translated(current, before, after):
    """Values equal to the original of the former language take the one of the new language."""
    if current == before:
        return after
    if isinstance(current, dict) and isinstance(before, dict) and isinstance(after, dict):
        return {key: _translated(value, before[key], after[key]) if key in before and key in after else value for key, value in current.items()}
    return current


def follow_language(old, code):
    """Returns the files that changed. A file that refuses must not stop the others nor the change of language."""
    root, changed = settings_store.ROOT, []
    defaults = root / 'settings/defaults'
    places = sorted({path.with_name(path.name.replace(f'.{language}.', '.')).relative_to(defaults)
                     for language in LANGUAGES.values() for path in defaults.rglob(f'*.{language}.*')})
    for place in places:
        used = _used(root, place)
        if place.name == 'pc_commands.json' or not used.is_file():
            continue
        try:
            before, after, current = (path.read_text(encoding='utf-8-sig') for path in (_variant(defaults / place, old), _variant(defaults / place, code), used))
            if place.suffix == '.json':
                before, after, current = map(json.loads, (before, after, current))
                value = _translated(current, before, after)
            else:
                value = after if current.split() == before.split() else current
            if value != current:
                settings_store.write(used, value)
                changed.append(place.as_posix())
        except (OSError, ValueError) as error:
            logging.warning('Original text not translated: %s (%s)', place, type(error).__name__)
    return changed
