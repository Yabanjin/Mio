"""Languages Mio may speak with one profile, on its Personality page (MainApp/config/langues_reponse.json).

Saved and restored with the page, like the sentences of replies_panel.
"""
import tkinter as tk
from tkinter import ttk

from anchored_section_menu import AnchoredSectionMenu
from i18n import language, tr
from settings_store import ROOT, read, write

NAMES = {'fr': 'Français', 'en': 'English', 'ja': '日本語'}


class LanguagesPanel(ttk.LabelFrame):
    """role: 'main', 'adult' (several languages) or 'child' (one language)."""

    def __init__(self, parent, role):
        super().__init__(parent, text='Reply language', padding=8)
        from response_language import profile_languages
        self.role, self.path = role, ROOT / 'MainApp/config/langues_reponse.json'
        value = read(self.path)
        row = ttk.Frame(self)
        row.pack(fill='x')
        if role == 'child':
            ttk.Label(row, text='Reply language in child mode:', font=('Segoe UI', 10, 'bold')).pack(side='left')
            self.choice = tk.StringVar(self, value=NAMES[value['child_reply_language']])
            AnchoredSectionMenu(row, textvariable=self.choice, values=tuple(NAMES.values()), state='readonly', width=14).pack(side='left', padx=8)
            help_text = ('When a child is detected, Mio replies only in this language, with the matching voice. '
                         'Mio never talks about child mode.')
        else:
            ttk.Label(row, text='Languages Mio may speak:', font=('Segoe UI', 10, 'bold')).pack(side='left', padx=(0, 8))
            current = profile_languages(value, role)
            self.ticks = {code: tk.BooleanVar(self, value=code in current) for code in NAMES}
            for code, name in NAMES.items():
                ttk.Checkbutton(row, text=name, variable=self.ticks[code]).pack(side='left', padx=(0, 12))
            help_text = ('Mio answers in the language used with her, among the ticked ones. A reply in another language is '
                         'written again. Spoken to in a language not ticked, she uses the first ticked one.')
        ttk.Label(self, text=help_text, wraplength=840, foreground='#94a3b8', justify='left').pack(fill='x', pady=(2, 0))
        self.saved = self.content()

    def content(self):
        if self.role == 'child':
            return next(code for code, name in NAMES.items() if name == self.choice.get())
        return [code for code, ticked in self.ticks.items() if ticked.get()]

    def dirty(self):
        return self.content() != self.saved

    def restore(self):
        if self.role == 'child':
            self.choice.set(NAMES.get(language(), NAMES['en']))
        else:
            for ticked in self.ticks.values():
                ticked.set(True)

    def check(self):
        if not self.content():
            raise ValueError(tr('Reply language: tick at least one language.'))

    def save(self):
        self.check()
        if not self.dirty():
            return
        value = read(self.path)
        if self.role == 'child':
            value['child_reply_language'] = self.content()
        else:
            value.setdefault('mode_languages', {})[self.role] = self.content()
        write(self.path, value)
        self.saved = self.content()
