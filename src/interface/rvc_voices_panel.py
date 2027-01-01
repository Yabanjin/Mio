"""Voice changer page: voice slot of each assistant, pitch of each slot, import and removal of voices."""
import json
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from anchored_section_menu import AnchoredSectionMenu
from i18n import tr, translate_tree
from settings_colors import apply_colors
from settings_store import ROOT
from ui_interaction import attach

sys.path.insert(0, str(ROOT / 'MeloTTS'))
from rvc import voices

SPEAKERS = (('local', 'Mio'), ('gemini', 'Gemini'), ('gpt', 'GPT'))


def slot_number(text, installed, speaker):
    try:
        slot = int(text.strip())
    except ValueError:
        slot = None
    if slot not in installed:
        raise ValueError(speaker + ': choose a voice in the list.')
    return slot


def pitch_number(text, slot):
    try:
        pitch = int(text.strip())
    except ValueError:
        pitch = None
    if pitch is None or abs(pitch) > voices.PITCH_LIMIT:
        raise ValueError(f'Voice {slot}: pitch, whole number from -{voices.PITCH_LIMIT} to {voices.PITCH_LIMIT}.')
    return pitch


class RvcVoicesPanel(ttk.Frame):
    """``fields`` receives the slots (settings/online/rvc_voices.json); the pitches are kept with each voice, so the
    page saves this panel too (check, dirty, save)."""

    def __init__(self, parent, value, fields):
        super().__init__(parent)
        self.result = None
        box = ttk.LabelFrame(self, text='Voice assigned to each model', padding=8)
        box.pack(fill='x', pady=5)
        for column, text in enumerate(('Model', 'Slot number', 'Installed voice')):
            ttk.Label(box, text=text, font=('Segoe UI', 10, 'bold')).grid(row=0, column=column, sticky='w', padx=(0, 10))
        self.slots, self.names, self.menus = {}, {}, {}
        for row, (key, label) in enumerate(SPEAKERS, 1):
            self.slots[key] = tk.StringVar(self, value=str(value[key]))
            self.names[key] = tk.StringVar(self)
            ttk.Label(box, text=label).grid(row=row, column=0, sticky='w', pady=4)
            ttk.Entry(box, textvariable=self.slots[key], width=6).grid(row=row, column=1, sticky='w')
            self.menus[key] = AnchoredSectionMenu(box, textvariable=self.names[key], state='readonly', width=32)
            self.menus[key].grid(row=row, column=2, sticky='w')
            self.menus[key].bind('<<ComboboxSelected>>', lambda event, key=key: self.slots[key].set(self.names[key].get().split(' — ')[0]))
            self.slots[key].trace_add('write', lambda *args, key=key: self.show_name(key))
            fields.append(((key,), lambda key=key, label=label: slot_number(self.slots[key].get(), self.installed, label)))
        self.table = ttk.LabelFrame(self, text='Installed voices and slot numbers', padding=8)
        self.table.pack(fill='x', pady=5)
        self.button = ttk.Button(self, text='Import a voice…', command=self.ask)
        self.button.pack(anchor='w', pady=4)
        self.status = ttk.Label(self, text='A voice you downloaded (RVC): its .pth file, or the ZIP that holds it. It takes the first free number, with its pitch at 0.',
                                wraplength=550, foreground='#94a3b8', justify='left')
        self.status.pack(fill='x')
        self.saved, self.pitches = {}, {}
        self.show()

    def show(self):
        """Read the installed voices again; pitches typed but not saved yet are kept."""
        typed = {slot: variable.get() for slot, variable in self.pitches.items() if variable.get() != self.saved.get(slot)}
        self.installed = voices.installed()
        self.saved = {slot: str(voice['pitch']) for slot, voice in self.installed.items()}
        self.pitches = {slot: tk.StringVar(self, value=typed.get(slot, pitch)) for slot, pitch in self.saved.items()}
        for widget in self.table.winfo_children():
            widget.destroy()
        for column, text in enumerate(('Number', 'Voice name', 'Pitch (semitones)')):
            ttk.Label(self.table, text=text, font=('Segoe UI', 10, 'bold')).grid(row=0, column=column, sticky='w', padx=(0, 14), pady=(0, 4))
        for row, (slot, voice) in enumerate(self.installed.items(), 1):
            ttk.Label(self.table, text=str(slot)).grid(row=row, column=0, sticky='w')
            ttk.Label(self.table, text=voice['name'], wraplength=280).grid(row=row, column=1, sticky='w', padx=(0, 14))
            ttk.Entry(self.table, textvariable=self.pitches[slot], width=6).grid(row=row, column=2, sticky='w', pady=2)
            ttk.Button(self.table, text='Remove', command=lambda slot=slot: self.remove(slot)).grid(row=row, column=3, padx=(8, 0))
        credits = [f"{slot} — {voice['credit']}" for slot, voice in self.installed.items() if voice.get('credit')]
        if credits:
            ttk.Label(self.table, text='\n'.join(credits), wraplength=550, foreground='#94a3b8', justify='left').grid(
                row=len(self.installed) + 1, column=0, columnspan=4, sticky='w', pady=(8, 0))
        for key, _ in SPEAKERS:
            self.menus[key].configure(values=[f"{slot} — {voice['name']}" for slot, voice in self.installed.items()])
            self.show_name(key)
        translate_tree(self)
        apply_colors(self)
        attach(self)

    def show_name(self, key):
        text = self.slots[key].get().strip()
        voice = self.installed.get(int(text)) if text.isdigit() else None
        self.names[key].set(f"{text} — {voice['name']}" if voice else tr('No voice with this number'))

    # ----- saved with the page ---------------------------------------------

    def check(self):
        for slot, variable in self.pitches.items():
            pitch_number(variable.get(), slot)

    def dirty(self):
        return any(variable.get() != self.saved[slot] for slot, variable in self.pitches.items())

    def restore(self):
        """The original settings give the slots of the assistants; the pitch of a voice belongs to the user."""

    def save(self):
        self.check()
        for slot, variable in self.pitches.items():
            if variable.get() != self.saved[slot]:
                voices.write(slot, self.installed[slot]['name'], pitch_number(variable.get(), slot))
                self.saved[slot] = variable.get()

    # ----- import and removal, at once -------------------------------------

    def ask(self):
        path = filedialog.askopenfilename(parent=self.winfo_toplevel(), title=tr('Import a voice…'),
                                          filetypes=[(tr('RVC voice'), '*.pth *.zip')])
        if path:
            self.add(path)

    def add(self, path):
        """The voice service's Python checks the file: the window itself has no PyTorch."""
        self.button.configure(state='disabled')
        self.status.configure(text=tr('Checking the voice…'))
        python = ROOT / 'MeloTTS/env/Scripts/python.exe'

        def work():
            try:
                done = subprocess.run([str(python) if python.is_file() else sys.executable, str(ROOT / 'MeloTTS/rvc/import_voice.py'), path],
                                      capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300,
                                      creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                self.result = json.loads(done.stdout.strip().splitlines()[-1])
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                self.result = {'error': 'This file is not an RVC voice, or it is damaged.'}
        threading.Thread(target=work, daemon=True, name='Mio-Voice-Import').start()
        self.after(100, self.finish)

    def finish(self):
        if self.result is None:
            self.after(100, self.finish)
            return
        result, self.result = self.result, None
        self.button.configure(state='normal')
        if 'error' in result:
            self.status.configure(text=tr('The voice was not imported.') + ' ' + tr(result['error']))
            messagebox.showerror(tr('Import a voice…'), tr(result['error']), parent=self.winfo_toplevel())
            return
        self.show()
        self.status.configure(text=tr('{0} is number {1}.').replace('{0}', result['name']).replace('{1}', str(result['slot'])))

    def remove(self, slot):
        name = self.installed[slot]['name']
        if any(variable.get().strip() == str(slot) for variable in self.slots.values()):
            messagebox.showinfo(tr('Remove'), tr('This voice is used by an assistant. Give it another voice first, then save.'),
                                parent=self.winfo_toplevel())
            return
        if messagebox.askyesno(tr('Remove'), tr('Delete this voice from Mio?') + f'\n\n{slot} — {name}\n\n' + tr('This cannot be undone.'),
                               icon='warning', default='no', parent=self.winfo_toplevel()):
            voices.remove(slot)
            self.show()
