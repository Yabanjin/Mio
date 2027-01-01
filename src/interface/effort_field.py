"""Thinking effort list, shown under the model on the pages of Mio, GPT and Gemini."""
import tkinter as tk
from tkinter import ttk

from anchored_section_menu import AnchoredSectionMenu
from i18n import tr
from llm_effort import AUTOMATIC_LOW, key, known, ordered

NAMES = {'none': 'No thinking', 'minimal': 'Minimal', 'low': 'Low', 'medium': 'Medium', 'high': 'High',
         'xhigh': 'Very high', 'max': 'Maximum'}
BILLED = ('Before answering, the model thinks in silence. You do not see this thinking, but it takes room in the reply '
          '({0} tokens at most, thinking included) and it is billed like text.')
PLAN = ('Before answering, the model thinks in silence. You do not see this thinking, but it uses up the limits of your '
        'ChatGPT account faster, and too much of it can cut the reply.')
ADVICE = ('Low levels: faster and cheaper replies, best for talking. High levels: more thinking, but slower, more '
          'expensive, and the sentence can be cut. Automatic: the usual setting of this model. '
          'The choice is kept for each model and never changes the memory.')
UNAVAILABLE = {
    'lmstudio': 'Not adjustable here: with LM Studio, thinking is set in LM Studio, in the settings of the model.',
    'anthropic_api': 'Not adjustable here: Claude ignores this setting on this connection. To choose the effort of Claude, use OpenRouter.',
    'opencode_api': 'Not adjustable here: OpenCode Zen does not say which levels its models accept.'}
UNKNOWN = 'The levels of this model are not known, or it does not think: only Automatic is offered.'
READ_LIST = 'Click “Read the models of the server” to get the levels of this model.'
OTHER_SERVER = 'This server does not say which levels it accepts. If Mio no longer answers, go back to Automatic.'


def plan_levels(rows):
    """Levels of the ChatGPT account models, for those that give them."""
    return {row['slug']: {'levels': ordered(row['levels']), 'default': row.get('default')}
            for row in rows if ordered(row.get('levels') or [])}


def router_levels(rows):
    """Levels written in OpenRouter's model list; the other services do not write them."""
    result = {}
    for row in rows:
        reasoning = row.get('reasoning')
        if 'supported_parameters' in row:  # an OpenRouter row: no levels = none to choose
            reasoning = reasoning if isinstance(reasoning, dict) else {}
            result[row['id']] = {'levels': ordered(reasoning.get('supported_efforts') or []),
                                 'default': reasoning.get('default_effort')}
    return result


class EffortField(ttk.Frame):
    def __init__(self, parent, efforts, engine, model, limit):
        """engine, model and limit are functions: the page can change them at any time."""
        super().__init__(parent)
        self.efforts = dict(efforts or {})
        self.engine, self.model, self.limit = engine, model, limit
        self.announced = {}  # levels read from the service itself, by engine:model
        self.levels = {}
        self.shown = tk.StringVar(self)
        ttk.Label(self, text='Thinking effort').pack(anchor='w', pady=(6, 0))
        self.menu = AnchoredSectionMenu(self, textvariable=self.shown, state='readonly')
        self.menu.pack()
        self.menu.bind('<<ComboboxSelected>>', self.choose)
        self.notes = [ttk.Label(self, wraplength=540, foreground='#94a3b8', justify='left') for _ in range(2)]
        for note in self.notes:
            note.pack(anchor='w', fill='x', pady=(2, 4))
        self.refresh()

    def announce(self, engine, rows):
        """rows: {model: {'levels', 'default'}} given by the service; they replace the built-in list."""
        self.announced.update({key(engine, model): row for model, row in rows.items()})
        self.refresh()

    def refresh(self, *_args):
        if not self.winfo_exists():
            return
        engine, model = self.engine(), self.model()
        place = key(engine, model)
        row = None if engine in UNAVAILABLE else self.announced.get(place) or known(engine, model)
        note = UNAVAILABLE.get(engine, '')
        if row is None and not note:
            if engine == 'openai' and model:
                row, note = {'levels': ['low', 'medium', 'high'], 'default': None}, OTHER_SERVER
            else:
                note = READ_LIST if engine == 'openrouter_api' and place not in self.announced else UNKNOWN
        row = row or {'levels': [], 'default': None}
        note = note or ('' if row['levels'] else UNKNOWN)
        saved = '' if engine in UNAVAILABLE else self.efforts.get(place, '')
        levels = ordered({*row['levels'], *([saved] if saved else [])})
        default = 'low' if engine in AUTOMATIC_LOW and row['levels'] else row['default']
        automatic = tr('Automatic') + (' (' + tr(NAMES[default]).lower() + ')' if default else '')
        self.levels = {automatic: '', **{tr(NAMES[level]): level for level in levels}}
        self.menu.configure(values=tuple(self.levels), state='readonly' if levels else 'disabled')
        self.shown.set(next(name for name, level in self.levels.items() if level == saved))
        if levels:
            cost = PLAN if engine == 'chatgpt_plan' else tr(BILLED).replace('{0}', str(self.limit()))
            texts = (tr(cost) + (' ' + tr(note) if note else ''), tr(ADVICE))
        else:
            texts = (tr(note), '')
        for label, text in zip(self.notes, texts):
            label.configure(text=text)

    def choose(self, _event=None):
        place, level = key(self.engine(), self.model()), self.levels[self.shown.get()]
        if level:
            self.efforts[place] = level
        else:
            self.efforts.pop(place, None)

    def value(self):
        return dict(self.efforts)
