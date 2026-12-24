"""On-demand, bounded live extraction display; no model or database access."""
import tkinter as tk
from tkinter.scrolledtext import ScrolledText
from collections import deque
from pathlib import Path
import json
from i18n import tr, translate_tree
from log_policy import memory_notice, settings as log_settings


class MemoryDebugWindow(tk.Toplevel):
    def __init__(self, master):
        super().__init__(master)
        self.title(tr('Mio — Memory extraction log'))
        self.geometry('1000x650')
        self.minsize(480, 300)
        self.configure(bg='#111827')
        self.on_close = None
        self.entries = deque(maxlen=120)
        self.provider = tk.StringVar(self, 'All')
        self.follow = tk.BooleanVar(self, True)
        bar = tk.Frame(self, bg='#111827')
        bar.pack(fill='x', padx=10, pady=8)
        for name in ('All', 'Mio', 'Gemini', 'GPT'):
            tk.Radiobutton(bar, text=name, variable=self.provider, value=name,
                           command=self.render, bg='#111827', fg='#eef2ff',
                           selectcolor='#334155', activebackground='#334155',
                           activeforeground='white', font=('Segoe UI', 11)).pack(side='left')
        tk.Button(bar, text='Clear the display', command=self.clear,
                  bg='#334155', fg='white').pack(side='right')
        tk.Checkbutton(bar, text='Follow', variable=self.follow, bg='#111827',
                       fg='white', selectcolor='#334155').pack(side='right', padx=8)
        tk.Label(self, text='Errors and refusals only • short reasons • full details saved',
                 bg='#111827', fg='#cbd5e1', anchor='w').pack(fill='x', padx=10)
        self.view = ScrolledText(self, wrap='word', font=('Segoe UI', 12 + log_settings()['font_increase_points']),
                                 bg='#090e18', fg='#e2e8f0', state='disabled')
        self.view.pack(fill='both', expand=True, padx=10, pady=10)
        from ui_interaction import attach
        attach(self)
        translate_tree(self)
        self.protocol('WM_DELETE_WINDOW', self.close)
        self.path = Path(__file__).resolve().parents[1] / 'logs/details/memory_extraction.jsonl'
        self.offset = 0
        self.file_id = None
        self.pending = b''
        self.poll_id = None
        self.bind('<Destroy>', self.destroyed, add='+')
        self.load_recent()
        self.poll()

    def load_recent(self):
        self.read_file(initial=True)

    def read_file(self, initial=False):
        """Tail the audit file directly, independently of Mio's awake state."""
        try:
            with self.path.open('rb') as stream:
                import os
                stat = os.fstat(stream.fileno())
                identity = (stat.st_dev, stat.st_ino)
                reset = initial or identity != self.file_id or stat.st_size < self.offset
                if reset:
                    self.offset = max(0, stat.st_size-512*1024) if initial else 0
                    self.pending = b''
                self.file_id = identity
                stream.seek(self.offset)
                if reset and self.offset:
                    stream.readline()
                chunk = stream.read(512*1024)
                self.offset = stream.tell()
            if not chunk:
                return
            lines = (self.pending+chunk).split(b'\n')
            self.pending = lines.pop()
            changed = False
            for raw in lines:
                try:
                    item = json.loads(raw.decode('utf-8'))
                    if item.get('stage') == 'Invalid format — limited retry' and item.get('details', {}).get('error') == 'Extraction: quotation absent from its source or invalid length':
                        item['stage'] = 'Quotation check — excerpt dropped'
                        item['details'] = dict(item['details'])
                        item['details'].pop('error', None)
                        item['details']['reason'] = 'Quotation not allowed for this source; work continues.'
                    reason = memory_notice(item.get('stage',''), item.get('details', {}))
                    if reason is None:
                        continue
                    self.entries.append(dict(provider=item.get('provider'),time=item.get('time'),stage=item.get('stage'),text=reason))
                    changed = True
                except (ValueError, UnicodeError):
                    continue
            if changed:
                self.render()
        except OSError:
            pass

    def poll(self):
        self.poll_id = None
        self.read_file()
        self.poll_id = self.after(500, self.poll)

    def destroyed(self, event):
        if event.widget is self and self.poll_id is not None:
            self.after_cancel(self.poll_id)
            self.poll_id = None

    def append(self, event):
        # UI events and the disk audit describe the same record; read disk once.
        self.read_file()

    def render(self):
        position = self.view.yview()[0]
        self.view.configure(state='normal')
        self.view.delete('1.0', 'end')
        names = {'local': 'Mio', 'gemini': 'Gemini', 'gpt': 'GPT'}
        for event in self.entries:
            name = names.get(event.get('provider'), event.get('provider', '?'))
            if self.provider.get() not in ('All', name):
                continue
            self.view.insert('end', f"[{event.get('time', '')}] {name} — {event.get('stage', '')}\n{event.get('text', '')}\n\n")
        self.view.configure(state='disabled')
        if self.follow.get():
            self.view.see('end')
        else:
            self.view.yview_moveto(position)

    def clear(self):
        self.entries.clear()
        self.render()

    def close(self):
        self.entries.clear()
        callback, self.on_close = self.on_close, None
        self.destroy()
        if callback:
            callback()
