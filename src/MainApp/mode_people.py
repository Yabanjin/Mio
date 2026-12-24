"""Child and second modes: the people ticked in the settings start them, by voice and/or camera.

Single source: MainApp/config/conditions_prompt.json (child_mode, woman_mode). The attitude itself is
written in the personality text of each mode, never here.
"""
import math

MODES = {'Child': 'child_mode', 'Adult': 'woman_mode'}
SENSES = ('voice', 'face')
NAME_CHARACTERS = 24
RESERVED_NAMES = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{n}' for n in range(1, 10)), *(f'LPT{n}' for n in range(1, 10))}
WELCOME_AGAIN_SECONDS = 3600  # the arrival sentence of a mode is never said twice within this time
ABSENCE_SECONDS = 60  # for a settings file saved before this delay existed


def known_people(recognition):
    """Names of the People cards, in their display order."""
    return list(dict.fromkeys([*recognition.get('aliases', {}).values(), *recognition.get('person_texts', {}),
                               *recognition.get('person_birth_dates', {})]))


def absence_seconds(mode):
    """Time without recognizing the voice or the face of its people before the mode stops by itself."""
    return mode.get('absence_seconds', ABSENCE_SECONDS)


def validate(conditions):
    ticked = {}
    for key in MODES.values():
        mode = conditions.get(key)
        if not isinstance(mode, dict):
            raise ValueError(key + ': mode settings are missing.')
        for option in ('enabled', 'latched'):
            if type(mode.get(option)) is not bool:
                raise ValueError(f'{key}.{option}: true or false expected.')
        delay = mode.get('face_confirm_seconds')
        if type(delay) not in (int, float) or not math.isfinite(delay) or not 0 <= delay <= 600:
            raise ValueError('Camera confirmation: enter a number of seconds from 0 to 600.')
        absence = absence_seconds(mode)
        if type(absence) not in (int, float) or not math.isfinite(absence) or not 0 <= absence <= 3600:
            raise ValueError('End of the mode without detection: enter a number of seconds from 0 to 3600.')
        people = mode.get('people')
        if not isinstance(people, dict) or any(
                not name.strip() or not isinstance(senses, dict) or any(type(senses.get(sense)) is not bool for sense in SENSES)
                for name, senses in people.items()):
            raise ValueError(key + '.people: each person needs voice and face, true or false.')
        ticked[key] = {name.casefold(): name for name, senses in people.items() if any(senses[sense] for sense in SENSES)}
    name = conditions['woman_mode'].get('display_name')
    if not isinstance(name, str) or not name.strip() or len(name) > NAME_CHARACTERS:
        raise ValueError(f'Mode name: enter 1 to {NAME_CHARACTERS} characters.')
    # The mode's personality text is stored in a file of the same name (MainApp/prompt/<name>.txt).
    if name != name.strip() or name.endswith('.') or any(ord(c) < 32 or c in '\\/:*?"<>|' for c in name):
        raise ValueError('Mode name: no spaces or dot at the end and none of \\ / : * ? " < > |, '
                         'because the personality text of the mode is saved in a file of this name.')
    if name.split('.')[0].upper() in RESERVED_NAMES:
        raise ValueError('Mode name: “' + name + '” is reserved by Windows for a device. Choose another name.')
    both = ticked['child_mode'].keys() & ticked['woman_mode'].keys()
    if both:
        raise ValueError('The same person cannot start both modes: ' + ', '.join(ticked['child_mode'][key] for key in sorted(both)))
    return conditions


def selected(conditions, role, *senses):
    """Case-folded names that start this mode through one of these senses (none when the mode is off)."""
    mode = conditions[MODES[role]]
    if not mode['enabled']:
        return set()
    return {name.casefold() for name, ticks in mode['people'].items() if any(ticks[sense] for sense in senses)}


def missing_people(conditions, recognition):
    """Ticked people without a People card any more (renamed or removed): they start nothing."""
    known = {name.casefold() for name in known_people(recognition)}
    return sorted({name for key in MODES.values() for name, ticks in conditions[key]['people'].items()
                   if any(ticks[sense] for sense in SENSES) and name.casefold() not in known})
