"""One settings form for language routing and external speech endpoints."""
import copy
import tkinter as tk
from tkinter import ttk

from anchored_section_menu import AnchoredSectionMenu  # list drawn inside the window (4K and zoom safe)
from french_voice_panel import FrenchVoicePanel
from i18n import tr
from voice_routing import LANGUAGES, validate


class VoiceEnginePanel(ttk.Frame):
    """simple: everyday page, engine and speed of each language; otherwise the external voice server (Advanced)."""
    def __init__(self, parent, value, fields, simple=False, speeds=None):
        super().__init__(parent)
        self.base = copy.deepcopy(value)
        self.vars = {}
        self.speeds = {name: tk.StringVar(self, value=str(speed)) for name, speed in (speeds or {}).items()}
        ttk.Label(self, text='Mio’s voice engine', font=('Segoe UI', 12, 'bold')).pack(anchor='w')
        ttk.Label(self, text='Voice used for each language. melo = the voice included with Mio.' if simple else
                  'The language of each voice is set to “external” in Mio’s voice › Voice engine and speed.',
                  wraplength=550).pack(fill='x', pady=8)
        if simple:
            self.languages_table()
            FrenchVoicePanel(self).pack(fill='x', pady=(8, 6))
        self.box = ttk.Frame(self)  # kept in both cases: a page saves every field of the file
        if not simple:
            self.box.pack(fill='x')
        self.external_server(value)
        fields.append(((), self.value))

    def languages_table(self):
        table = ttk.Frame(self)
        table.pack(anchor='w', pady=6)
        table.columnconfigure(1, minsize=24)
        ttk.Label(table, text='Voice engine').grid(row=0, column=0, sticky='w')
        ttk.Label(table, text='Speed (1 = normal)').grid(row=0, column=2, sticky='w')
        for number, (language, key) in enumerate(LANGUAGES.items()):
            ttk.Label(table, text=language, font=('Segoe UI', 10, 'bold')).grid(row=2 * number + 1, column=0, sticky='w', pady=(8, 0))
            engine = self.vars[key] = tk.StringVar(self, value=self.base.get(key, 'melo'))
            AnchoredSectionMenu(table, textvariable=engine, values=('melo', 'external'), state='readonly', width=16).grid(
                row=2 * number + 2, column=0, sticky='w')
            if language in self.speeds:
                ttk.Entry(table, textvariable=self.speeds[language], width=8).grid(row=2 * number + 2, column=2, sticky='w')
        ttk.Label(self, text='The speed applies to the voice included with Mio (melo). 1.2: a little faster; 0.9: a little slower. From 0.5 to 2; far from 1, the voice sounds less natural.', wraplength=550, foreground='#94a3b8', justify='left').pack(fill='x', pady=(2, 6))

    def external_server(self, value):
        ttk.Separator(self.box).pack(fill='x', pady=10)
        ttk.Label(self.box, text='External voice engine connection', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        for key, title in (('external_url', 'Speech address'), ('external_health_url', 'Health check address'),
                           ('external_format', 'Request format'), ('external_model', 'External model (OpenAI)'),
                           ('external_voice', 'External voice (OpenAI)')):
            self.row(key, title, self.base.get(key, ''), ('text', 'melo', 'openai') if key == 'external_format' else None)
        ttk.Label(self.box, text='Expected audio: a .wav file (RIFF/WAVE with header; 16-bit signed PCM recommended). The server must return the file bytes directly in the HTTP response, not JSON, base64, a link or raw PCM without header. The sample rate is read from the WAV file.\nExternal voice (OpenAI): a voice name known by your server, not an audio file. External model: the speech model name on that server.\nJSON request format: text sends {"text": ...}; melo adds the language code; openai sends input, model, voice and response_format=wav. This engine is never downloaded or started automatically.', wraplength=550).pack(fill='x', pady=8)
        for language in LANGUAGES:
            self.row('language:' + language, 'External code — ' + language, value['language_codes'][language])
        ttk.Label(self.box, text='Codes are sent only with the melo format. Model and voice are sent only with the openai format. Addresses and choices are saved here and applied with Save + Reload. Melo is not started when every language uses the external engine.', wraplength=550).pack(fill='x', pady=8)

    def row(self, key, title, initial, choices=None):
        ttk.Label(self.box, text=title).pack(anchor='w', pady=(5, 0))
        variable = self.vars[key] = tk.StringVar(self, value=initial)
        if choices:
            AnchoredSectionMenu(self.box, textvariable=variable, values=choices, state='readonly').pack(fill='x')
        else:
            ttk.Entry(self.box, textvariable=variable).pack(fill='x')

    def value(self):
        result = copy.deepcopy(self.base)
        for key, variable in self.vars.items():
            if key.startswith('language:'):
                result['language_codes'][key.split(':', 1)[1]] = variable.get()
            else:
                result[key] = variable.get()
        return validate(result)

    def speed_values(self):
        result = {}
        for language, variable in self.speeds.items():
            try:
                speed = float(variable.get().strip().replace(',', '.'))
            except ValueError:
                speed = 0
            if not 0.5 <= speed <= 2:
                raise ValueError(tr('Voice speed: enter a number from 0.5 to 2.') + ' (' + tr(language) + ')')
            result[language] = speed
        return result
