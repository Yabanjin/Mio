"""Sentences Mio says by herself (MainApp/reponse_auto), edited on the page they belong to.

Each page shows only its own sentences: the sleep sentence under the sleep commands, the welcome of a
family mode under the people who start it, and so on. They are saved with the page's Save button.
"""
import copy
from tkinter import ttk
import tkinter as tk

from anchored_section_menu import AnchoredSectionMenu
from i18n import tr
from settings_store import ROOT, read, write

FOLDER = 'MainApp/reponse_auto/'
LANGUAGES = ('French', 'English', 'Japanese')
WELCOME_CHILD = ('Sentence said when a ticked person arrives, seen by the camera or heard', 'arrivee_enfant/phrases.json', ())
WELCOME_OTHER = ('Sentence said when a ticked person arrives, seen by the camera or heard', 'arrivee_femme/phrases.json', ())
# page name (view, or folder of the voice commands) -> (title, file, place in the file)
PAGES = {
    'voice-words': (('When Mio wakes up', 'bienvenue/phrases.json', ()),
                    ('When Mio asks you to let her speak', 'demander_parole/phrases.json', ('user',)),
                    ('When Mio asks somebody else to let her speak ({name}: the person)', 'demander_parole/phrases.json', ('others',)),
                    ('When you tell her no, or later', 'demander_parole/compris.json', ()),
                    ('When you switch to Mio', 'provider_switch/phrases.json', ('local',)),
                    ('When you switch to GPT', 'provider_switch/phrases.json', ('gpt',)),
                    ('When you switch to Gemini', 'provider_switch/phrases.json', ('gemini',))),
    'mise_en_sommeil': (('When Mio goes to sleep', 'pause/reponse.json', ()),),
    'couper_la_parole': (('When you stop Mio', 'stop/reponse.json', ()),),
    'interrompre_mode_femme': (('When this mode ends', 'annulation_mode/phrases.json', ()),),
    'voice-engine': (('When something failed', 'erreur/phrases.json', ()),
                     ('When a reply could not be read to the end', 'interruption_lecture/phrases.json', ())),
}


def page_replies(path):
    return PAGES.get(path.stem) or PAGES.get(path.parent.name) or ()


class RepliesPanel(ttk.LabelFrame):
    def __init__(self, parent, entries):
        super().__init__(parent, text='Sentences Mio says by herself', padding=8)
        self.rows = []
        ttk.Label(self, text='Said at once, without the language model. Choose the language that matches the text: it decides '
                  'the voice and the pronunciation. {assistant_name} is replaced by the assistant’s name.',
                  wraplength=840, foreground='#94a3b8', justify='left').pack(fill='x', pady=(0, 4))
        names = {tr(language): language for language in LANGUAGES}
        for title, name, place in entries:
            path = ROOT / FOLDER / name
            if not path.is_file():
                continue
            part = read(path)
            for key in place:
                part = part[key]
            ttk.Label(self, text=title, font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(8, 0))
            segments = part.get('segments', [part])
            for index, segment in enumerate(segments):
                line = ttk.Frame(self)
                line.pack(fill='x', pady=2)
                spoken = segment.get('language', 'Japanese')
                language = tk.StringVar(self, value=next((shown for shown, real in names.items() if real == spoken), spoken))
                AnchoredSectionMenu(line, textvariable=language, values=tuple(names), state='readonly', width=11).pack(side='right', padx=(6, 0))
                text = tk.StringVar(self, value=segment['text'])
                ttk.Entry(line, textvariable=text).pack(side='left', fill='x', expand=True)
                self.rows.append((path, place, index if 'segments' in part else None, text, language, names))
        self.saved = self.content()

    def content(self):
        return [(text.get(), language.get()) for _path, _place, _index, text, language, _names in self.rows]

    def dirty(self):
        return self.content() != self.saved

    def restore(self):
        """Original sentences shown; the page's Save button keeps them."""
        import json
        from simple_fields import default_file
        for path, place, index, text, language, names in self.rows:
            original = default_file(ROOT, path)
            if not original.is_file():
                continue
            part = json.loads(original.read_text(encoding='utf-8-sig'))
            for key in place:
                part = part[key]
            segments = part.get('segments', [part])
            if (index or 0) < len(segments):
                segment = segments[index or 0]
                text.set(segment['text'])
                language.set(next((shown for shown, real in names.items() if real == segment.get('language')), language.get()))

    def check(self):
        if any(not text.strip() for text, _language in self.content()):
            raise ValueError(tr('Sentences Mio says by herself: a sentence cannot be empty.'))

    def save(self):
        """Writes only the files whose sentences changed; everything else in them is kept."""
        self.check()
        if not self.dirty():
            return
        files = {}
        for (path, place, index, text, language, names), old in zip(self.rows, self.saved):
            if (text.get(), language.get()) == old:
                continue
            value = files.setdefault(path, copy.deepcopy(read(path)))
            part = value
            for key in place:
                part = part[key]
            target = part if index is None else part['segments'][index]
            target['text'] = text.get().strip()
            target['language'] = names.get(language.get(), language.get())
        for path, value in files.items():
            write(path, value)
        self.saved = self.content()
