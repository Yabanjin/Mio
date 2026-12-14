"""Plain explanations of the Settings pages, fields and buttons.

The English texts are in explanations.json, their translations in locales/<code>.json.
A page is named by "folder/file", by its view name, or by its folder. A name starting with "+" is the
Advanced version of a page that also exists among the everyday ones. Texts returned here are already
in the interface language; {mode} is replaced by the name the user gave to the second family mode.
"""
import json
from functools import lru_cache
from pathlib import Path
from i18n import tr


@lru_cache(maxsize=1)
def data():
    return json.loads((Path(__file__).resolve().parent / 'explanations.json').read_text(encoding='utf-8'))


def mode_name():
    """Name of the second family mode, as typed by the user (Family modes page)."""
    path = Path(__file__).resolve().parent.parent / 'MainApp/config/conditions_prompt.json'
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))['woman_mode']['display_name']
    except (OSError, ValueError, KeyError):
        return 'Adult'


def shown(text):
    text = tr(text)
    return text.replace('{mode}', mode_name()) if '{mode}' in text else text


def names(path, advanced):
    path = Path(path)
    plain = (path.parent.name + '/' + path.name, path.stem, path.name, path.parent.name)
    return tuple('+' + name for name in plain) + plain if advanced else plain


def find(table, path, advanced):
    return next((table[name] for name in names(path, advanced) if name in table), None)


def page_text(path, advanced=False):
    text = find(data()['pages'], path, advanced)
    return shown(text) if text else None


def field(path, keys, advanced=False):
    """(label, explanation) of one field; None for a part without its own text."""
    table = find(data()['fields'], path, advanced) or {}
    keys = [str(key) for key in keys]
    for start in range(len(keys)):
        for name in ('/'.join(keys[start:]), '/'.join(keys[start:-1] + ['*'])):
            if name in table:
                label, text = table[name]
                return shown(label) if label else None, shown(text) if text else None
    return None, None


def group(path, keys, advanced=False):
    """Title above a group of fields, or None."""
    table = find(data()['groups'], path, advanced) or {}
    keys = [str(key) for key in keys]
    for end in range(len(keys) - 1, 0, -1):
        for start in range(end):
            name = '/'.join(keys[start:end])
            if name in table:
                return shown(table[name])
    return None


def buttons(path, advanced=False, restorable=False):
    """[(button name, what it does)] for the box at the bottom of a page."""
    table = data()['buttons']
    rows = list(find(table, path, advanced) or ())
    if restorable:
        rows += table['+*']
    if Path(path).stem == 'memory-browser':  # this page has its own Save, applied at once
        rows += [row for row in table['*'] if row[0] == 'Close']
    else:
        rows += table['*']
    return [(tr(name), shown(text)) for name, text in rows]
