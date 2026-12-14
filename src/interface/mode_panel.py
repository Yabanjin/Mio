"""Child and flirt modes: options, people who start them (voice / camera) and child-safe outfit.

Used by General › Family modes (saved by the page) and by the Child and partner personality pages
(saved at once through on_change). One file: MainApp/config/conditions_prompt.json.
"""
import copy
import tkinter as tk
from tkinter import ttk

from i18n import tr
from settings_store import ROOT, read
import mode_people

GREY, RED = '#94a3b8', '#ff5555'
DELAY_ERRORS = {'face_confirm_seconds': 'Camera confirmation: enter a number of seconds from 0 to 600.',
                'absence_seconds': 'End of the mode without detection: enter a number of seconds from 0 to 3600.'}
OTHER = {'child_mode': 'woman_mode', 'woman_mode': 'child_mode'}


class ModePanel(ttk.Frame):
    def __init__(self, parent, value, modes=('child_mode', 'woman_mode'), on_change=None, replies=False):
        super().__init__(parent)
        self.data = copy.deepcopy(value)
        self.on_change = on_change
        self.pending = None
        self.delays = {}
        self.replies = [] if replies else None  # welcome sentences, saved by the page with the rest
        self.people = mode_people.known_people(read(ROOT / 'MainApp/config/contexte_reconnaissance.json'))
        for mode in modes:
            self.mode_box(mode)
        self.status = ttk.Label(self, text='', wraplength=840, justify='left')
        self.status.pack(fill='x', pady=(4, 0))
        self.bind('<Destroy>', self.flush)

    def value(self):
        """Complete file content; refuses an invalid value instead of changing it."""
        for (mode, key), delay in self.delays.items():
            try:
                number = float(delay.get().strip().replace(',', '.'))
            except ValueError as error:
                raise ValueError(tr(DELAY_ERRORS[key])) from error
            self.data[mode][key] = int(number) if number.is_integer() else number
        return copy.deepcopy(mode_people.validate(self.data))

    def message(self, text, color=RED):
        self.status.configure(text=text, foreground=color)

    def changed(self, *_):
        self.message('')
        if self.on_change is not None:  # typed text: saved once, half a second after the last key
            if self.pending is not None:
                self.after_cancel(self.pending)
            self.pending = self.after(500, self.store)

    def store(self):
        self.pending = None
        try:
            self.on_change(self.value())
            self.message(tr('Saved. Save + Reload applies it.'), '#4ade80')
        except (OSError, ValueError) as error:
            self.message(str(error))

    def flush(self, event):
        if event.widget is self and self.pending is not None:
            self.pending = None
            try:
                self.on_change(self.value())
            except (OSError, ValueError, tk.TclError):
                pass  # invalid text left in a field: the last valid settings stay saved

    def delay(self, box, mode, key, text, value):
        row = ttk.Frame(box)
        row.pack(fill='x', pady=(4, 4))
        ttk.Label(row, text=text).pack(side='left')
        typed = self.delays[mode, key] = tk.StringVar(self, value=str(value))
        entry = ttk.Entry(row, textvariable=typed, width=6)
        entry.pack(side='left', padx=8)
        typed.trace_add('write', self.changed)
        return entry

    def option(self, box, mode, key, text, then=lambda: None):
        ticked = tk.BooleanVar(self, value=self.data[mode][key])

        def update():
            self.data[mode][key] = ticked.get()
            then()
            self.changed()
        ttk.Checkbutton(box, text=text, variable=ticked, command=update).pack(anchor='w')

    def mode_box(self, mode):
        data = self.data[mode]
        # The second mode carries the name typed by the user, never a fixed one.
        box = ttk.LabelFrame(self, text='Child mode' if mode == 'child_mode' else tr('Mode: ') + data['display_name'], padding=8)
        box.pack(fill='x', pady=(0, 10))
        if mode == 'woman_mode':
            row = ttk.Frame(box)
            row.pack(fill='x', pady=(0, 4))
            ttk.Label(row, text='Mode name:', font=('Segoe UI', 10, 'bold')).pack(side='left')
            name = tk.StringVar(self, value=data['display_name'])

            def renamed(*_):
                data['display_name'] = name.get().strip()
                box.configure(text=tr('Mode: ') + data['display_name'])
                self.changed()
            short = self.register(lambda proposed: len(proposed) <= mode_people.NAME_CHARACTERS)
            ttk.Entry(row, textvariable=name, width=26, validate='key', validatecommand=(short, '%P')).pack(side='left', padx=8)
            name.trace_add('write', renamed)
            ttk.Label(box, text='Shown at the top of the chat. This mode suits anyone: a partner, a friend, a grandparent, a guest… '
                      'How Mio talks to them is written in its text: LLM > Personality.',
                      wraplength=840, foreground=GREY, justify='left').pack(fill='x', pady=(0, 6))
        self.option(box, mode, 'enabled', 'Mode on')
        self.option(box, mode, 'latched', 'Stays on until its end voice command, even when the person leaves',
                    then=lambda: show_absence())
        self.delay(box, mode, 'face_confirm_seconds', 'Seconds in front of the camera before it starts:', data['face_confirm_seconds'])
        absence = self.delay(box, mode, 'absence_seconds', 'Seconds without detection before it stops:', mode_people.absence_seconds(data))

        def show_absence():  # no delay when the mode waits for its voice command
            absence.configure(state='disabled' if data['latched'] else 'normal')
        show_absence()
        ttk.Label(box, text='Counted again from zero each time the person is recognized, by voice or camera. 0: the mode stops as soon as '
                  'the person is no longer recognized. Not used when the mode stays on until its voice command.',
                  wraplength=840, foreground=GREY, justify='left').pack(fill='x', pady=(0, 8))
        self.people_table(box, mode)
        if mode == 'child_mode':
            self.safe_outfit(box)
        if self.replies is not None:
            from replies_panel import RepliesPanel, WELCOME_CHILD, WELCOME_OTHER
            panel = RepliesPanel(box, (WELCOME_CHILD if mode == 'child_mode' else WELCOME_OTHER,))
            panel.pack(fill='x', pady=(10, 0))
            self.replies.append(panel)

    def people_table(self, box, mode):
        ttk.Label(box, text='People who start this mode', font=('Segoe UI', 10, 'bold')).pack(anchor='w')
        ttk.Label(box, text='Same list as General > People. Voice: as soon as Mio recognizes the voice. '
                  'Camera: after the delay above. Nobody ticked: the mode never starts.',
                  wraplength=840, foreground=GREY, justify='left').pack(fill='x', pady=(2, 4))
        people = self.data[mode]['people']
        gone = [name for name, ticks in people.items() if name not in self.people and any(ticks.values())]
        if gone:
            ttk.Label(box, text=tr('No longer in the People list, so without effect: ') + ', '.join(gone)
                      + tr('. Tick the right person again.'), wraplength=840, foreground=RED, justify='left').pack(fill='x', pady=(0, 4))
        if not self.people:
            ttk.Label(box, text='No one yet: add people in General > People first.', foreground=RED).pack(anchor='w')
            return
        table = ttk.Frame(box)
        table.pack(anchor='w', pady=(0, 6))
        for row, name in enumerate(self.people):
            ttk.Label(table, text=name, width=22).grid(row=row, column=0, sticky='w', pady=2)
            for column, (sense, title) in enumerate((('voice', 'Voice recognition'), ('face', 'Face recognition')), 1):
                ticked = tk.BooleanVar(self, value=people.get(name, {}).get(sense, False))
                ttk.Checkbutton(table, text=title, variable=ticked,
                                command=lambda n=name, s=sense, v=ticked: self.tick(mode, n, s, v)
                                ).grid(row=row, column=column, sticky='w', padx=(0, 18), pady=2)

    def tick(self, mode, name, sense, ticked):
        other = self.data[OTHER[mode]]['people'].get(name, {})
        if ticked.get() and any(other.values()):
            ticked.set(False)
            self.message(name + tr(': already ticked for the other mode. Untick it there first.'))
            return
        people = self.data[mode]['people']
        for gone in [known for known in people if known not in self.people]:
            del people[gone]  # cards that no longer exist leave with the first new choice
        people.setdefault(name, {'voice': False, 'face': False})[sense] = ticked.get()
        if not any(people[name].values()):
            del people[name]
        self.changed()

    def safe_outfit(self, box):
        """One outfit at most, ticked in the list read from App Avatar."""
        ttk.Label(box, text='Safe outfit', font=('Segoe UI', 10, 'bold')).pack(anchor='w')
        ttk.Label(box, text='Put on instantly when a child is detected (voice or camera), without the language model. '
                  'Tick the safe outfit; untick all: the outfit does not change.',
                  wraplength=840, foreground=GREY, justify='left').pack(fill='x', pady=(2, 4))
        ttk.Label(box, text='Warning: Mio remembers this outfit by its ID number only. If you reorder, add or remove avata'
                  'rs in App Avatar, come back here and choose the matching ID again.',
                  wraplength=840, foreground='#fcd34d', justify='left').pack(fill='x', pady=(0, 4))
        current = ttk.Label(box, text='', wraplength=840, justify='left')
        current.pack(fill='x')
        outfits = ttk.Frame(box)

        def show_current():
            from avatar_commands import catalogue
            chosen = str(self.data.get('child_avatar_id') or '')
            name = catalogue().get(chosen, '')
            current.configure(text=tr('Current safe outfit: ID ') + chosen + (' — ' + name if name else '') if chosen
                              else tr('No safe outfit chosen.'))

        def get_list():
            from avatar_commands import catalogue
            for widget in outfits.winfo_children():
                widget.destroy()
            entries = catalogue()
            if not entries:
                ttk.Label(outfits, text=tr('No outfit found in App Avatar.'), foreground=RED).pack(anchor='w')
                return
            ticks = {}

            def ticked(outfit):
                for other, variable in ticks.items():  # only one at a time
                    if other != outfit:
                        variable.set(False)
                self.data['child_avatar_id'] = outfit if ticks[outfit].get() else ''
                show_current()
                self.changed()
            for outfit, name in sorted(entries.items(), key=lambda item: int(item[0])):
                ticks[outfit] = tk.BooleanVar(self, value=outfit == str(self.data.get('child_avatar_id') or ''))
                ttk.Checkbutton(outfits, text='ID ' + outfit + (' — ' + name if name else ''), variable=ticks[outfit],
                                command=lambda i=outfit: ticked(i)).pack(anchor='w')
        show_current()
        ttk.Button(box, text='Get the list', command=get_list).pack(anchor='w', pady=4)
        outfits.pack(fill='x')
