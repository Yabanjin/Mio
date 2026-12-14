"""Interface language: English source texts plus translation catalogs.

The code is written in English. Each other language has a catalog in
``locales/<code>.json`` mapping English text to its translation. The choice is
stored in ``settings/components/language.json`` (``interface_language``) and
edited in Settings › General › Language.

Translation happens in two ways:

* ``translate_tree(widget)`` translates the visible text of a window once it is
  built (labels, buttons, check boxes, frames), so most code needs no change;
* ``tr(text)`` translates a message created later (errors, status lines).

A text missing from the catalog stays in English. Long texts may be built from
several catalog entries: known sentences inside them are translated too.
Adding a language only requires a new catalog file.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = ROOT / 'settings/components/language.json'
LOCALES = Path(__file__).resolve().parent / 'locales'
_cache = {}
_pattern_cache = {}


def available_languages():
    """English plus every catalog in locales/: adding a language only needs its file.
    The shown name comes from the catalog's "__language_name__" entry (else its code)."""
    result = {'English': 'en'}
    for path in sorted(LOCALES.glob('*.json')):
        try:
            name = json.loads(path.read_text(encoding='utf-8')).get('__language_name__') or path.stem
        except (OSError, ValueError):
            continue
        result[name] = path.stem
    return result


LANGUAGES = available_languages()


def language():
    """Code of the chosen interface language ('en' when unset or unknown)."""
    try:
        code = json.loads(SETTINGS.read_text(encoding='utf-8-sig')).get('interface_language', 'en')
    except (OSError, ValueError):
        return 'en'
    return code if code in LANGUAGES.values() else 'en'


def catalog(code=None):
    """English → translation pairs of a language, longest English texts first."""
    code = code or language()
    if code == 'en':
        return {}
    if code not in _cache:
        try:
            pairs = json.loads((LOCALES / (code + '.json')).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            pairs = {}
        _cache[code] = dict(sorted(pairs.items(), key=lambda item: -len(item[0])))
    return _cache[code]


def _patterns(code):
    """Messages holding values: "{0}: whole number required." matches any name in place of {0}."""
    if code not in _pattern_cache:
        rows = []
        for english, translated in catalog(code).items():
            if not re.search(r'\{\d\}', english):
                continue
            seen, parts = set(), []
            for piece in re.split(r'(\{\d\})', english):
                if re.fullmatch(r'\{\d\}', piece):
                    parts.append(f'(?P=v{piece[1]})' if piece in seen else f'(?P<v{piece[1]}>.*?)')
                    seen.add(piece)
                else:
                    parts.append(re.escape(piece))
            rows.append((re.compile(''.join(parts), re.S), translated))
        _pattern_cache[code] = rows
    return _pattern_cache[code]


def _exact(text, code):
    """Translation of a whole message, with or without values; None when the catalog does not hold it."""
    pairs = catalog(code)
    if text in pairs:
        return pairs[text]
    for pattern, translated in _patterns(code):
        found = pattern.fullmatch(text)
        if found:
            values = found.groupdict()
            return re.sub(r'\{(\d)\}', lambda m: (_exact(values.get('v' + m[1], ''), code) or values.get('v' + m[1], '')), translated)
    return None


def tr(text, code=None):
    """Translated text: whole-text match first, then known sentences (12+ characters) inside it."""
    pairs = catalog(code)
    if not pairs or not isinstance(text, str) or not text.strip():
        return text
    code = code or language()
    whole = _exact(text, code)
    if whole is not None:
        return whole
    for english, translated in pairs.items():
        if len(english) >= 12 and english in text:
            text = text.replace(english, translated)
        elif english.endswith(': ') and english in text:
            # Short line labels such as "Purpose: " are translated only at the start of a line.
            text = re.sub('(?m)^' + re.escape(english), lambda _m, value=translated: value, text)
    return text


def translate_tree(widget, code=None):
    """Translate the 'text' of every widget under ``widget`` (run after a window or page is built)."""
    if not catalog(code):
        return
    def visit(item):
        try:
            if 'text' in item.keys():
                current = str(item.cget('text'))
                translated = tr(current, code)
                if translated != current:
                    item.configure(text=translated)
                    item._mio_text = (current, translated)  # source kept for switch_tree
        except Exception:
            pass  # some widgets expose 'text' without allowing changes
        for child in item.winfo_children():
            visit(child)
    visit(widget)


def set_text(widget, english):
    """Change the text of a widget after its window was translated: shown in the chosen language."""
    shown = tr(english)
    widget.configure(text=shown)
    widget._mio_text = (english, shown)


def switch_tree(widget, old, code, skip=None):
    """Put an open window (texts and menus) from language ``old`` into ``code``, without rebuilding it."""
    reverse = {translated: english for english, translated in catalog(old).items()}

    def visit(item):
        if item is skip:
            return
        try:
            if hasattr(item, 'retranslate'):
                item.retranslate()
            elif 'text' in item.keys():
                current = str(item.cget('text'))
                english, shown = getattr(item, '_mio_text', ('', None))
                if shown != current:
                    english = reverse.get(current, current)
                translated = tr(english, code)
                if translated != current:
                    item.configure(text=translated)
                item._mio_text = (english, translated)
            elif 'tearoff' in item.keys() and item.index('end') is not None:  # a menu
                for index in range(item.index('end') + 1):
                    if item.type(index) not in ('separator', 'tearoff'):
                        current = str(item.entrycget(index, 'label'))
                        item.entryconfigure(index, label=tr(reverse.get(current, current), code))
        except Exception:
            pass  # one widget that refuses must not leave the others in the old language
        for child in item.winfo_children():
            visit(child)
    visit(widget)
