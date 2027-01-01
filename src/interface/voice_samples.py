"""Edit a profile's speaker reference list: record a sample, add or remove files (audio files are never changed)."""
import os
from pathlib import Path
from tkinter import ttk, filedialog, messagebox
from i18n import tr


class VoiceSamples(ttk.Frame):
    def __init__(self, parent, profile_file, references, profile_name, person=None):
        super().__init__(parent)
        self.person = person or (lambda: profile_name)  # name typed in the card, read when recording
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
        self.list.heading('file', text=tr('Audio file'))
        self.list.heading('state', text=tr('File status'))
        self.list.column('file', width=300, minwidth=100, stretch=True)
        self.list.column('state', width=90, minwidth=80, stretch=False)
        scrollbar = ttk.Scrollbar(table, orient='vertical', command=self.list.yview)
        self.list.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        self.list.pack(side='left', fill='both', expand=True)
        actions = ttk.Frame(self)
        actions.pack(fill='x', pady=5)
        ttk.Button(actions, text='Record a sample', command=self.toggle_recorder).pack(side='left', padx=(0, 6))
        ttk.Button(actions, text='Add files…', command=self.add_samples).pack(side='left')
        self.remove_button = ttk.Button(actions, text='Remove selected', command=self.remove_selected)
        self.remove_button.pack(side='left', padx=6)
        self.count = ttk.Label(actions)
        self.count.pack(side='right')
        self.location = ttk.Label(self, text='', wraplength=500)
        self.location.pack(fill='x')
        self.location.bind('<Configure>', lambda event: self.location.configure(wraplength=max(120, event.width)))
        self.note = ttk.Label(self, text='Record this person here, or add files where they speak alone, so Mio recognizes their voice. '
                  'Do not move the files afterwards.',
                  wraplength=500)
        self.note.pack(fill='x', pady=(4, 8))
        from voice_recorder import VoiceRecorder
        self.recorder = VoiceRecorder(self, self.person, self.add_recording)  # shown by “Record a sample”
        self.list.bind('<<TreeviewSelect>>', self.selection_changed)
        self.list.bind('<Delete>', self.remove_selected)
        self.refresh()

    def toggle_recorder(self):
        if self.recorder.winfo_manager():
            self.recorder.close()
            self.recorder.pack_forget()
        else:
            self.recorder.pack(fill='x', pady=(4, 8), before=self.note)

    def add_recording(self, path):
        path = Path(path).resolve()
        self.references.append(path.relative_to(self.base).as_posix() if path.is_relative_to(self.base) else str(path))
        self.refresh()
        return 'Recording added to the list. Click Save below to let Mio use it.'

    def resolve(self, reference):
        return (self.base / reference).resolve()

    def refresh(self):
        self.list.delete(*self.list.get_children())
        for index, reference in enumerate(self.references):
            path = self.resolve(reference)
            self.list.insert('', 'end', iid=str(index),
                             values=(path.name, tr('Found' if path.is_file() else 'Missing')))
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
            messagebox.showerror(tr('Unable to add sample'), tr(str(error)), parent=self.winfo_toplevel())
            return
        first = len(self.references)
        self.references.extend(new)
        self.refresh()
        if new:
            self.list.selection_set([str(index) for index in range(first, len(self.references))])
            self.list.see(str(first))
        else:
            self.location.configure(text=tr('These samples are already listed.'))

    def remove_selected(self, event=None):
        for index in sorted((int(item) for item in self.list.selection()), reverse=True):
            del self.references[index]
        self.refresh()
        return 'break'

    def get(self):
        return list(self.references)
