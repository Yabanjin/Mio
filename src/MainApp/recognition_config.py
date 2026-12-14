"""Shared validation for recognition context edited in the UI."""
import math
from string import Formatter


def field_limits():
    from context_budget import local_profile
    return local_profile()['personal_information_fields']


def personal_information(value, recognized_names):
    """One card per person; birthdays remain available even when not recognized."""
    recognized = set(recognized_names)
    names = list(dict.fromkeys(list(value.get('aliases', {}).values())
                + list(value.get('person_texts', {})) + list(value.get('person_birth_dates', {}))))
    lines = []
    for name in names:
        birthday = value.get('person_birth_dates', {}).get(name, '')
        text = value.get('person_texts', {}).get(name, '').strip() if name in recognized else ''
        details = '; '.join(part for part in (('DOB '+birthday) if birthday else '', text) if part)
        if details:
            lines.append(name+': '+details)
    return '\n'.join(lines)


def personal_usage(value):
    from context_budget import estimate
    names = set(value.get('aliases', {}).values()) | set(value.get('person_texts', {}))
    return estimate(personal_information(value, names))


def validate(value):
    if not isinstance(value, dict):
        raise ValueError('The recognition settings must be a JSON object.')
    for key in ('aliases', 'person_texts', 'person_birth_dates'):
        mapping = value.get(key, {})
        if not isinstance(mapping, dict) or any(not isinstance(name, str) or not name.strip() for name in mapping):
            raise ValueError((str(key) + ': names required.'))
    aliases = value.get('aliases', {})
    texts = value.get('person_texts', {})
    delay = value['face_context_confirm_seconds']
    if any(not isinstance(text, str) or not text.strip() for text in aliases.values()):
        raise ValueError('Each spelling must point to a name.')
    if any(not isinstance(text, str) for text in texts.values()):
        raise ValueError('The notes about people must be text.')
    caps = field_limits()
    birthdays = value.get('person_birth_dates', {})
    from datetime import datetime, date
    import re
    for name,birthday in birthdays.items():
        if not isinstance(birthday,str) or len(birthday) != caps['date_characters'] or not re.fullmatch(r'\d{2}/\d{2}/\d{4}',birthday):
            raise ValueError(('Birth date of ' + str(name) + ': enter DD/MM/YYYY, or leave it empty.'))
        try:
            parsed = datetime.strptime(birthday,'%d/%m/%Y').date()
        except ValueError as error:
            raise ValueError(('The birth date of ' + str(name) + ' does not exist.')) from error
        if parsed > date.today():
            raise ValueError(('The birth date of ' + str(name) + ' cannot be in the future.'))
    names = set(aliases.values()) | set(texts) | set(birthdays)
    if len({name.casefold() for name in names}) != len(names):
        raise ValueError('Each person needs a different name.')
    from context_budget import estimate, local_profile
    caps = field_limits()
    for name in names:
        if estimate(name) > caps['name_tokens']:
            raise ValueError(('Name too long: ' + str(caps['name_tokens']) + ' estimated tokens at most per person.'))
    for name, text in texts.items():
        if estimate(text) > caps['text_tokens']:
            raise ValueError(('The note about ' + str(name) + ' is too long: ' + str(caps['text_tokens']) + ' estimated tokens at most.'))
    if len(names) > 4:
        raise ValueError('4 people at most.')
    if any(key != key.strip().casefold() for key in aliases):
        raise ValueError('Spellings must be in lower case, without spaces at either end.')
    if type(delay) not in (int, float) or not math.isfinite(delay) or delay < 0:
        raise ValueError('The camera delay must be zero or more.')
    for key in ('ignored_names', 'self_voice_names'):
        if not isinstance(value.get(key), list) or any(not isinstance(name, str) or not name.strip() for name in value[key]):
            raise ValueError((str(key) + ': list of names required.'))
    for key in ('face_template', 'speaker_template'):
        text = value.get(key)
        if not isinstance(text, str):
            raise ValueError((str(key) + ': text expected here.'))
        if estimate(text) > caps['template_tokens']:
            raise ValueError((str(key) + ': ' + str(caps['template_tokens']) + ' estimated tokens at most for this sentence.'))
        try:
            if any(field != 'names' or spec or conversion for _, field, spec, conversion in Formatter().parse(text) if field is not None):
                raise ValueError()
            text.format(names='Personne')
        except (ValueError, KeyError, IndexError) as error:
            raise ValueError('Only {names} can be used as a placeholder, without any format.') from error
    if personal_usage(value) > local_profile()['reserves']['personal_information']:
        raise ValueError('The four cards and the recognition sentences are too long together. Shorten the notes.')
    return value
