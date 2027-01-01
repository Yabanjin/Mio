"""Choice of Mio's French voice: the included one, or a voice installed from a .miovoice file."""
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from anchored_section_menu import AnchoredSectionMenu
from i18n import tr
from settings_store import ROOT

sys.path.insert(0, str(ROOT / 'MeloTTS'))
import french_voice

APPLY = 'Click Save + Reload to hear it.'


class FrenchVoicePanel(ttk.Frame):
    def __init__(self, parent):
        super().__init__(parent)
        self.result = None
        ttk.Label(self, text='Mio’s French voice', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        self.voice = tk.StringVar(self)
        self.row = ttk.Frame(self)
        self.row.pack(anchor='w', pady=4)
        self.menu = AnchoredSectionMenu(self.row, textvariable=self.voice, state='readonly', width=30)
        self.menu.grid(row=0, column=0, sticky='w')
        self.button = ttk.Button(self.row, text='Install a voice…', command=self.ask)
        self.button.grid(row=0, column=1, padx=(8, 0))
        self.status = ttk.Label(self, text='Got a voice file (.miovoice)? Install it here: Mio copies it and uses it for French.',
                                wraplength=550, foreground='#94a3b8', justify='left')
        self.status.pack(fill='x')
        self.show()
        self.voice.trace_add('write', self.choose)

    def show(self):
        """The installed voices, with the one in use selected."""
        self.current = french_voice.chosen()
        self.names = {tr(french_voice.INCLUDED): french_voice.INCLUDED, **{name: name for name in french_voice.installed()}}
        self.voice.set(tr(self.current))
        self.menu.configure(values=tuple(self.names))

    def choose(self, *_):
        name = self.names.get(self.voice.get())
        if name is None or name == self.current:
            return
        try:
            french_voice.choose(name)
        except (OSError, KeyError) as error:
            self.status.configure(text=tr(str(error)))
            return
        self.current = name
        self.status.configure(text=tr('French voice: {0}.').replace('{0}', self.voice.get()) + ' ' + tr(APPLY))

    def ask(self):
        path = filedialog.askopenfilename(parent=self.winfo_toplevel(), title=tr('Choose the voice file'),
                                          filetypes=[(tr('Mio voice'), '*.miovoice')])
        if path:
            self.install(path)

    def install(self, path):
        """In the background: the file holds about 200 MB."""
        self.button.configure(state='disabled')
        self.status.configure(text=tr('Installing the voice…'))

        def work():
            try:
                self.result = french_voice.install(path), None
            except (OSError, ValueError) as error:
                self.result = None, str(error)
        threading.Thread(target=work, daemon=True, name='Mio-Voice-Install').start()
        self.after(100, self.finish)

    def finish(self):
        if self.result is None:
            self.after(100, self.finish)
            return
        (name, error), self.result = self.result, None
        self.button.configure(state='normal')
        self.show()
        if error:
            self.status.configure(text=tr('The voice was not installed.') + ' ' + tr(error))
            messagebox.showerror(tr('Install a voice…'), tr(error), parent=self.winfo_toplevel())
        else:
            self.status.configure(text=tr('French voice: {0}.').replace('{0}', name) + ' ' + tr(APPLY))
