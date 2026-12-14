"""Edit a profile's speaker reference list without changing audio files."""
import os
from pathlib import Path
from tkinter import ttk, filedialog, messagebox


class VoiceSamples(ttk.Frame):
    def __init__(self, parent, profile_file, references, profile_name):
        super().__init__(parent)
        self.base = Path(profile_file).parent.resolve()
        self.references = list(references)
        ttk.Label(self, text='Recordings of their voice',
                  font=('Segoe UI', 11, 'bold')).pack(anchor='w', pady=(10, 4))
        table = ttk.Frame(self)
        table.pack(fill='x')
        style = ttk.Style(self)
        style.configure('MioSamples.Treeview', background='#090e18',
                        fieldbackground='#090e18', foreground='#d1d5db',
                        font=('Segoe UI', 11), rowheight=28)
        style.map('MioSamples.Treeview', background=[('selected', '#335b85')],
                  foreground=[('selected', '#ffffff')])
        self.list = ttk.Treeview(table, columns=('file', 'state'), show='headings',
                                 height=4, selectmode='extended', style='MioSamples.Treeview')
        self.list.heading('file', text='Audio file')
        self.list.heading('state', text='File status')
        self.list.column('file', width=300, minwidth=100, stretch=True)
        self.list.column('state', width=90, minwidth=80, stretch=False)
        scrollbar = ttk.Scrollbar(table, orient='vertical', command=self.list.yview)
        self.list.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        self.list.pack(side='left', fill='both', expand=True)
        actions = ttk.Frame(self)
        actions.pack(fill='x', pady=5)
        ttk.Button(actions, text='Add files…', command=self.add_samples).pack(side='left')
        self.remove_button = ttk.Button(actions, text='Remove selected', command=self.remove_selected)
        self.remove_button.pack(side='left', padx=6)
        self.count = ttk.Label(actions)
        self.count.pack(side='right')
        self.location = ttk.Label(self, text='', wraplength=500)
        self.location.pack(fill='x')
        self.location.bind('<Configure>', lambda event: self.location.configure(wraplength=max(120, event.width)))
        ttk.Label(self, text='Add a few recordings of this person speaking alone, so Mio recognizes their voice. '
                  'Do not move the files afterwards.',
                  wraplength=500).pack(fill='x', pady=(4, 8))
        self.list.bind('<<TreeviewSelect>>', self.selection_changed)
        self.list.bind('<Delete>', self.remove_selected)
        self.refresh()

    def resolve(self, reference):
        return (self.base / reference).resolve()

    def refresh(self):
        self.list.delete(*self.list.get_children())
        for index, reference in enumerate(self.references):
            path = self.resolve(reference)
            self.list.insert('', 'end', iid=str(index),
                             values=(path.name, 'Found' if path.is_file() else 'Absent'))
        from i18n import tr
        self.count.configure(text=str(len(self.references)) + ' ' + tr('file(s)'))
        self.selection_changed()

    def selection_changed(self, event=None):
        selected = self.list.selection()
        self.remove_button.configure(state='normal' if selected else 'disabled')
        self.location.configure(text=str(self.resolve(self.references[int(selected[0])])) if selected else '')

    def add_samples(self):
        selected = filedialog.askopenfilenames(parent=self.winfo_toplevel(),
            title='Add voice recognition files', initialdir=str(self.base),
            filetypes=[('Audio files', '*.wav *.flac *.ogg *.aiff *.aif'), ('WAV files', '*.wav')])
        if not selected:
            return
        known = {os.path.normcase(str(self.resolve(value))) for value in self.references}
        new = []
        try:
            for filename in selected:
                path = Path(filename).resolve()
                if not path.is_file() or path.suffix.lower() not in {'.wav', '.flac', '.ogg', '.aiff', '.aif'}:
                    raise ValueError('Choose an existing WAV, FLAC, OGG or AIFF audio file: ' + path.name)
                key = os.path.normcase(str(path))
                if key in known:
                    continue
                known.add(key)
                new.append(str(path.relative_to(self.base)) if path.is_relative_to(self.base) else str(path))
        except (OSError, ValueError) as error:
            messagebox.showerror('Unable to add sample', str(error), parent=self.winfo_toplevel())
            return
        first = len(self.references)
        self.references.extend(new)
        self.refresh()
        if new:
            self.list.selection_set([str(index) for index in range(first, len(self.references))])
            self.list.see(str(first))
        else:
            self.location.configure(text='These samples are already listed.')

    def remove_selected(self, event=None):
        for index in sorted((int(item) for item in self.list.selection()), reverse=True):
            del self.references[index]
        self.refresh()
        return 'break'

    def get(self):
        return list(self.references)
