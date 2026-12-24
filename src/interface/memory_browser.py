"""Inline, paginated editor for independent memories; no dialog windows or ML imports."""

import sys as _identity_sys
from pathlib import Path as _IdentityPath
_identity_sys.path.insert(0, str(_IdentityPath(__file__).resolve().parent.parent / 'MainApp'))
from identity_settings import PRIMARY_MODE
import json
import queue
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import tkinter as tk
from tkinter import ttk
from anchored_section_menu import AnchoredSectionMenu
from tkinter.scrolledtext import ScrolledText
from settings_colors import apply_colors
from i18n import tr
from microphone_settings import StatusLabel

MEMORIES = (('Mio', 'local'), ('Gemini', 'gemini'), ('GPT', 'gpt'), ('Mio–Gemini–GPT exchanges', 'shared'))
STATES = {'All': 'all', 'Active': 'active', 'To check': 'review', 'Disabled': 'disabled', 'Deleted': 'deleted'}
STATE_LABELS = {'active': 'Active', 'legacy': 'Active (older)', 'review': 'To check', 'disabled': 'Disabled', 'deleted': 'Deleted', 'superseded': 'Replaced'}
# Names stored in the memory database: they never follow the editable mode name.
CATEGORIES = {'Personal': PRIMARY_MODE, 'Family': 'Famille', 'Mio': 'Mio', 'Adult mode': 'Adult', 'Child mode': 'Child'}
PROPERTIES = {'Other': 'other', 'Preference': 'preference', 'Identity': 'identity', 'How it works': 'operation', 'Relation': 'relationship', 'Birth date': 'birth_date', 'Name': 'name', 'Hair color': 'hair_color', 'Eye color': 'eye_color'}

class ShownText(tk.StringVar):
    """Messages follow the interface language."""
    def set(self, value):
        super().set(tr(value))


class MemoryBrowser(ttk.Frame):
    def __init__(self, parent, root, on_dirty=None):
        super().__init__(parent)
        import importlib.util
        from pathlib import Path
        spec = importlib.util.spec_from_file_location('mio_inline_memory_client', Path(root) / 'interface/memory_browser_client.py')
        client_module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(client_module)
        self.client = client_module.MemoryClient(root)
        self.on_dirty = on_dirty or (lambda dirty: None)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='Memory-Editor')
        self.results = queue.Queue()
        self.busy = False
        self.closed = False
        self.loading = False
        self.item = None
        self.initial = None
        self.pending_delete = False
        self.offset = 0
        self.total = 0
        self.namespace = 'local'
        self.tab_index = 0
        # Lists in the interface language; the stored names stay the same.
        self.states = {tr(name): value for name, value in STATES.items()}
        self.categories = {tr(name): value for name, value in CATEGORIES.items()}
        self.properties = {tr(name): value for name, value in PROPERTIES.items()}
        self.filter_value = tr('All')
        self.query_value = ''
        self.search_timer = None
        self.poll_timer = None
        self.status_text = ShownText(value='')
        self.query = tk.StringVar()
        self.filter = tk.StringVar(value=tr('All'))
        self.enabled = tk.BooleanVar(value=True)
        self.category = tk.StringVar(value=tr('Personal'))
        self.entity = tk.StringVar()
        self.property = tk.StringVar(value=tr('Other'))
        self.confirm_shared = False
        self.pending_saved = None
        self.notebook = ttk.Notebook(self, height=1)
        for name, _ in MEMORIES:
            self.notebook.add(ttk.Frame(self.notebook), text=tr(name))
        self.notebook.pack(fill='x')
        self.notebook.bind('<<NotebookTabChanged>>', self.change_memory)
        self.usage = StatusLabel(self, text='', wraplength=600)
        self.usage.pack(fill='x', pady=5)
        ttk.Label(self, text='Each tab is separate. Edit an entry, then Save. A deleted entry can be restored.', wraplength=620).pack(fill='x', pady=(0,4))
        toolbar = ttk.Frame(self)
        toolbar.pack(fill='x', pady=4)
        ttk.Label(toolbar, text='Search').pack(side='left')
        entry = ttk.Entry(toolbar, textvariable=self.query, width=18)
        entry.pack(side='left', fill='x', expand=True, padx=5)
        entry.bind('<Return>', lambda event: self.apply_filter())
        self.query.trace_add('write', self.search_changed)
        box = AnchoredSectionMenu(toolbar, textvariable=self.filter, state='readonly', values=tuple(self.states), width=13)
        box.pack(side='left', padx=3)
        box.bind('<<ComboboxSelected>>', lambda event: self.apply_filter())
        # Narrow window (portrait screen): the two buttons go on a second line.
        if self.winfo_toplevel().winfo_width() < 760:
            toolbar = ttk.Frame(self)
            toolbar.pack(fill='x', pady=(0, 4))
        ttk.Button(toolbar, text='Refresh', command=self.reload_current).pack(side='left')
        self.add_button = ttk.Button(toolbar, text='Add', command=self.new)
        self.add_button.pack(side='left', padx=4)
        self.summary = StatusLabel(self, wraplength=600)
        self.summary.pack(fill='x')
        # Inline messages stay above the editor, including unsaved-change warnings.
        self.banner = ttk.Label(self, textvariable=self.status_text, foreground='#ffcf80', wraplength=620)
        self.banner.pack(fill='x', pady=4)
        # Side by side in a wide window, list above details in a narrow one (portrait screen).
        wide = self.winfo_toplevel().winfo_width() >= 760
        content = ttk.Panedwindow(self, orient='horizontal' if wide else 'vertical')
        content.pack(fill='both', expand=True)
        table = ttk.Frame(content)
        content.add(table, weight=2)
        style = ttk.Style(self)
        style.configure('MemoryBrowser.TNotebook', background='#111827')
        style.configure('MemoryBrowser.TNotebook.Tab', foreground='#111827', background='#dbe4f0', font=('Segoe UI',11), padding=(6,5))
        # Windows native tabs keep a light surface even when a background is set.
        style.map('MemoryBrowser.TNotebook.Tab', foreground=[('disabled','#64748b'), ('selected','#111827'), ('!disabled','#111827')], background=[('selected','#dbe4f0')])
        self.notebook.configure(style='MemoryBrowser.TNotebook')
        style.configure('MemoryBrowser.Treeview', background='#090e18', fieldbackground='#090e18', foreground='#eef2ff', rowheight=30, font=('Segoe UI', 11))
        style.map('MemoryBrowser.Treeview', background=[('selected', '#335b85')], foreground=[('selected', '#ffffff')])
        self.list = ttk.Treeview(table, columns=('text', 'state'), show='headings', selectmode='browse', height=7, style='MemoryBrowser.Treeview')
        self.list.heading('text', text=tr('Memory'))
        self.list.heading('state', text=tr('State'))
        self.list.column('text', width=185, minwidth=100)
        self.list.column('state', width=95, minwidth=75, stretch=False)
        scroll = ttk.Scrollbar(table, orient='vertical', command=self.list.yview)
        self.list.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.list.pack(fill='both', expand=True)
        self.list.bind('<<TreeviewSelect>>', self.select)
        pager = ttk.Frame(table)
        pager.pack(fill='x', pady=4)
        self.previous = ttk.Button(pager, text='Previous', command=lambda: self.page(-1))
        self.previous.pack(side='left')
        self.next = ttk.Button(pager, text='Next', command=lambda: self.page(1))
        self.next.pack(side='right')
        self.editor = ttk.Frame(content, padding=(8, 0, 0, 0))
        content.add(self.editor, weight=3)
        self.title = StatusLabel(self.editor, text='Choose a memory in the list.', wraplength=400)
        self.title.pack(fill='x')
        self.explanation = StatusLabel(self.editor, text='Edit the text here. Save is available only when the entry changes.', wraplength=400)
        self.explanation.pack(fill='x', pady=4)
        self.text = ScrolledText(self.editor, height=5, wrap='word', font=('Segoe UI', 11), undo=True)
        self.text.pack(fill='both', expand=True)
        self.text.bind('<<Modified>>', self.modified)
        self.counter = StatusLabel(self.editor)
        self.counter.pack(anchor='e')
        row = ttk.Frame(self.editor)
        row.pack(fill='x')
        self.category_box = AnchoredSectionMenu(row, textvariable=self.category, values=tuple(self.categories), state='readonly', width=16)
        self.category_box.pack(anchor='w', fill='x', pady=(0, 3))
        ttk.Label(row, text='About (person or subject)').pack(anchor='w')
        self.entity_box = ttk.Entry(row, textvariable=self.entity)
        self.entity_box.pack(fill='x')
        ttk.Label(row, text='Kind of information — check it if the meaning changes').pack(anchor='w')
        self.property_box = AnchoredSectionMenu(row, textvariable=self.property, values=tuple(self.properties), state='readonly')
        self.property_box.pack(fill='x')
        self.entity.trace_add('write', self.changed)
        self.property.trace_add('write', self.changed)
        self.use_check = ttk.Checkbutton(row, text='Use this memory', variable=self.enabled)
        self.use_check.pack(anchor='w', fill='x')
        self.enabled.trace_add('write', self.changed)
        self.category.trace_add('write', self.changed)
        actions = ttk.Frame(self.editor)
        actions.pack(fill='x', pady=5)
        self.save_button = ttk.Button(actions, text='Save', command=self.save, state='disabled')
        self.save_button.pack(side='left')
        self.cancel_button = ttk.Button(actions, text='Cancel', command=self.cancel, state='disabled')
        self.cancel_button.pack(side='left', padx=5)
        self.delete_button = ttk.Button(actions, text='Delete', command=self.delete, state='disabled')
        self.delete_button.pack(side='right')
        self.confirm_button = ttk.Button(self.editor, text='Confirm this conclusion', command=self.confirm_decision)
        self.confirm_bar = ttk.Frame(self.editor)
        ttk.Label(self.confirm_bar, text='Delete this memory? It can still be restored.', wraplength=350).pack(fill='x')
        ttk.Button(self.confirm_bar, text='Confirm deletion', command=self.delete_confirmed).pack(side='left')
        ttk.Button(self.confirm_bar, text='Keep the memory', command=self.cancel_delete).pack(side='left', padx=4)
        self.origin_button = ttk.Button(self.editor, text='Show the source and corrections', command=self.toggle_origin)
        self.origin_button.pack(anchor='w', pady=3)
        self.origin = ScrolledText(self.editor, height=6, wrap='word', font=('Segoe UI', 10), state='disabled')
        self.origin_shown = False
        self.rows = {}
        self.list_suppressed = False
        self.bind('<Destroy>', self.destroyed, add='+')
        self.bind('<Configure>', self.resize, add='+')
        self.editor.bind('<Configure>', self.resize_editor, add='+')
        apply_colors(self)
        self.clear()
        self.refresh()

    def resize(self, event):
        if event.widget is self:
            for label in (self.usage,self.summary,self.banner):
                label.configure(wraplength=max(180,event.width-15))

    def resize_editor(self, event):
        width=max(160,event.width-12)
        self.title.configure(wraplength=width)
        self.explanation.configure(wraplength=width)

    def dirty(self):
        return bool(self.initial is not None and self.values() != self.initial)

    def values(self):
        return (self.text.get('1.0', 'end-1c'), self.enabled.get(), self.category.get(), self.confirm_shared, self.entity.get(), self.property.get())

    def allow_leave(self):
        if self.busy:
            self.status_text.set('An operation is running. Wait for it to finish before changing page.')
            return False
        if self.dirty():
            self.status_text.set('Unsaved change: click Save or Cancel before leaving this entry.')
            return False
        return True

    def run(self, work, done):
        if self.busy or self.closed:
            return
        self.busy = True
        self.update_buttons()
        def operation():
            try:
                result = work()
                if not self.closed:
                    self.results.put((done, result, None))
            except Exception as exc:
                if not self.closed:
                    self.results.put((done, None, str(exc)))
        self.executor.submit(operation)
        self.poll_timer = self.after(60, self.poll)

    def poll(self):
        self.poll_timer = None
        if self.closed:
            return
        try:
            done, result, error = self.results.get_nowait()
        except queue.Empty:
            self.poll_timer = self.after(60, self.poll)
            return
        self.busy = False
        if error:
            self.status_text.set(error)
        else:
            done(result)
        if self.closed:
            return  # Save + Reload may have destroyed this editor after success.
        self.update_buttons()

    def destroyed(self, event):
        if event.widget is not self or self.closed:
            return
        self.closed = True
        for timer in (self.search_timer, self.poll_timer):
            if timer:
                try:
                    self.after_cancel(timer)
                except tk.TclError:
                    pass
        for variable in (self.query,self.filter,self.enabled,self.category,self.entity,self.property):
            try:
                for modes, name in variable.trace_info():
                    variable.trace_remove(modes,name)
            except tk.TclError:
                pass
        # Normal navigation is blocked while an operation is running. On page exit,
        # completed workers can therefore be joined immediately without network waits.
        self.executor.shutdown(wait=not self.busy, cancel_futures=True)
        self.rows.clear()
        self.item = self.initial = self.pending_saved = None
        self.client = None
        self.on_dirty = lambda dirty: None
        while not self.results.empty():
            try:
                self.results.get_nowait()
            except queue.Empty:
                break

    def change_memory(self, event=None):
        index = self.notebook.index(self.notebook.select())
        if index == self.tab_index:
            return
        if not self.allow_leave():
            self.notebook.select(self.tab_index)
            return
        self.tab_index = index
        self.namespace = MEMORIES[index][1]
        self.offset = 0
        self.clear()
        self.refresh()

    def search_changed(self, *args):
        if self.search_timer:
            self.after_cancel(self.search_timer)
        self.search_timer = self.after(400, self.apply_filter)

    def reload_current(self):
        if self.busy:
            return
        if not self.dirty():
            self.apply_filter()
            return
        if not self.item or self.item.get('id') is None:
            self.status_text.set('New entry: save or cancel before refreshing.')
            return
        draft = self.values()
        def reloaded(latest):
            if latest['state'] == 'deleted':
                self.status_text.set('This entry was deleted elsewhere. Your draft stays visible; copy it before cancelling to see the deletion.')
                return
            self.show(latest)
            self.loading = True
            self.text.delete('1.0', 'end')
            self.text.insert('1.0', draft[0])
            self.enabled.set(draft[1])
            self.category.set(draft[2])
            self.confirm_shared = draft[3]
            self.entity.set(draft[4])
            self.property.set(draft[5])
            self.text.edit_reset()
            self.text.edit_modified(False)
            self.loading = False
            self.update_buttons()
            self.status_text.set('Entry refreshed, draft kept. Check the corrections before saving. Cancel shows the last saved version.')
        self.run(lambda: self.client.detail(self.namespace, self.item['id']), reloaded)

    def apply_filter(self):
        self.search_timer = None
        if not self.allow_leave():
            if self.filter.get() != self.filter_value:
                self.filter.set(self.filter_value)
            return
        self.query_value = self.query.get()
        self.filter_value = self.filter.get()
        self.offset = 0
        self.clear()
        self.refresh()

    def refresh(self):
        namespace = self.namespace
        def work():
            result = self.client.list(namespace, self.query_value, self.states[self.filter_value], self.offset)
            result['used'] = self.client.usage(namespace)
            return result
        self.status_text.set('Reading the memory…')
        self.run(work, self.loaded)

    def loaded(self, result):
        self.list_suppressed = True
        self.list.delete(*self.list.get_children())
        self.rows = {str(r['id']): r for r in result['items']}
        for key, row in self.rows.items():
            self.list.insert('', 'end', iid=key, values=(row['fact'].replace('\n', ' '), tr(STATE_LABELS.get(row['state'], row['state']))))
        self.list_suppressed = False
        self.total = result['total']
        counts = result['counts']
        self.summary.configure(text=f"{self.total} result(s) · {counts.get('active',0)+counts.get('legacy',0)} active · {counts.get('review',0)} to check · {counts.get('disabled',0)} disabled · {counts.get('deleted',0)} deleted")
        self.usage.configure(text=('Memory enabled in Customize; changes apply to the next recalls.' if result['used'] else 'Memory disabled: you can still browse and correct it; this does not turn it back on.'))
        self.status_text.set('No memory for this filter.' if not self.rows else 'Select an entry. Changes stay in this memory only.')
        if self.pending_saved is not None:
            item = self.pending_saved
            self.pending_saved = None
            self.show(item)
            key = str(item['id'])
            if self.list.exists(key):
                self.list_suppressed = True
                self.list.selection_set(key)
                self.list_suppressed = False
            self.status_text.set('Saved in this memory only.' if item['state'] != 'deleted' else 'Deleted. Use the Deleted filter to restore it.')

    def select(self, event=None):
        if self.list_suppressed:
            return
        selection = self.list.selection()
        if not selection:
            return
        key = selection[0]
        if self.item and str(self.item.get('id')) == key:
            return
        if not self.allow_leave():
            if self.item and str(self.item.get('id')) in self.rows:
                self.list_suppressed = True
                self.list.selection_set(str(self.item['id']))
                self.list_suppressed = False
            return
        row = self.rows.get(key)
        if row:
            self.run(lambda: self.client.detail(self.namespace, row['id']), self.show)

    def show(self, item):
        self.loading = True
        self.item = item
        self.cancel_delete()
        self.text.configure(state='normal')
        self.text.delete('1.0', 'end')
        self.text.insert('1.0', item.get('fact', ''))
        shared = self.namespace == 'shared'
        self.enabled.set(item.get('state') in (('active', 'review') if shared else ('active', 'legacy')))
        self.category.set(next((k for k, v in self.categories.items() if v == item.get('context')), tr('Personal')))
        self.confirm_shared = False
        self.entity.set(item.get('entity', ''))
        self.property.set(next((k for k, v in self.properties.items() if v == item.get('property')), tr('Other')))
        self.initial = self.values()
        self.text.edit_reset()
        self.text.edit_modified(False)
        self.loading = False
        when = self.date(item.get('created_at'))
        self.title.configure(text=('New entry' if item.get('id') is None else tr(STATE_LABELS.get(item.get('state'), 'Memory')) + ' · ' + when))
        self.explanation.configure(text=('Decision kept: editing or confirming this text records your choice. The original AI messages are kept.' if shared else 'Edit the text here. Its search data is recalculated when you save.'))
        self.use_check.configure(text=tr('Let the assistants use this exchange' if shared else 'Use this memory'))
        self.category_box.configure(state='disabled' if shared or item.get('state') == 'deleted' else 'readonly')
        if shared and item.get('state') == 'review':
            self.confirm_button.pack(anchor='w', pady=3, before=self.origin_button)
        else:
            self.confirm_button.pack_forget()
        self.set_origin(item)
        if item.get('state') == 'deleted':
            self.text.configure(state='disabled')
        self.status_text.set('')
        self.update_buttons()

    @staticmethod
    def date(value):
        try:
            return datetime.fromtimestamp(float(value)).strftime('%d/%m/%Y %H:%M')
        except (ValueError, TypeError, OSError):
            return tr('unknown date')

    def set_origin(self, item):
        source = item.get('source_text') or tr('Original source not available for this older memory.')
        if self.namespace == 'shared' and item.get('source_text'):
            try:
                source = '\n\n'.join(str(r.get('speaker', 'AI')) + ': ' + str(r.get('text', r.get('message',''))) for r in json.loads(item['source_text']))
            except (ValueError, TypeError):
                pass
            source = tr('Topic: ') + item.get('topic', '') + '\n\n' + source + '\n\n' + tr('First conclusion:') + '\n' + item.get('original_conclusion', '')
        text = tr('Source') + ' (' + self.date(item.get('source_time') or item.get('created_at')) + ')\n' + source
        if item.get('reason'):
            text += '\n\n' + tr('State: ') + tr(item['reason'])
        for change in item.get('changes', []):
            text += '\n\n' + self.date(change['date']) + ' — ' + tr({'create': 'Added by hand', 'update': 'Corrected by hand', 'delete': 'Deleted', 'restore': 'Restored'}.get(change['action'], change['action']))
            if change['previous_text']:
                text += '\n' + tr('Previous text: ') + change['previous_text']
        self.origin.configure(state='normal')
        self.origin.delete('1.0', 'end')
        self.origin.insert('1.0', text)
        self.origin.configure(state='disabled')

    def toggle_origin(self):
        self.origin_shown = not self.origin_shown
        if self.origin_shown:
            self.origin.pack(fill='both', expand=True, pady=4)
        else:
            self.origin.pack_forget()

    def clear(self):
        self.show({'id': None, 'fact': '', 'context': PRIMARY_MODE, 'state': 'active'})
        self.item = None
        self.initial = None
        self.text.configure(state='disabled')
        self.title.configure(text='Choose a memory in the list.')
        self.confirm_button.pack_forget()
        self.update_buttons()

    def modified(self, event=None):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self.changed()

    def changed(self, *args):
        if not self.loading:
            self.cancel_delete()
            self.update_buttons()

    def update_buttons(self):
        if not hasattr(self, 'save_button'):
            return
        dirty = self.dirty()
        editable = bool(self.item is not None and self.item.get('state') != 'deleted' and not self.busy)
        self.save_button.configure(state='normal' if editable and dirty else 'disabled')
        self.cancel_button.configure(state='normal' if dirty and not self.busy else 'disabled')
        exists = bool(self.item and self.item.get('id') is not None)
        self.delete_button.configure(text=tr('Restore' if exists and self.item.get('state') == 'deleted' else 'Delete'), state='normal' if exists and not self.busy and not dirty else 'disabled')
        self.add_button.configure(state='normal' if not self.busy and self.namespace != 'shared' else 'disabled')
        self.previous.configure(state='normal' if not self.busy and self.offset > 0 else 'disabled')
        self.next.configure(state='normal' if not self.busy and self.offset + 30 < self.total else 'disabled')
        self.confirm_button.configure(state='normal' if editable else 'disabled')
        self.use_check.configure(state='normal' if editable else 'disabled')
        self.text.configure(state='normal' if editable else 'disabled')
        self.category_box.configure(state='readonly' if editable and self.namespace != 'shared' else 'disabled')
        self.entity_box.configure(state='normal' if editable and self.namespace != 'shared' else 'disabled')
        self.property_box.configure(state='readonly' if editable and self.namespace != 'shared' else 'disabled')
        self.counter.configure(text=str(len(self.text.get('1.0','end-1c'))) + (' / 3500 characters' if self.namespace == 'shared' else f' / {self.client.fact_limit} characters'))
        self.on_dirty(dirty and not self.busy)

    def new(self):
        if self.allow_leave() and self.namespace != 'shared':
            self.list_suppressed = True
            self.list.selection_remove(*self.list.selection())
            self.list_suppressed = False
            self.show({'id': None, 'fact': '', 'context': PRIMARY_MODE, 'state': 'active'})
            self.text.focus_set()

    def cancel(self):
        if self.busy:
            return
        if self.item and self.item.get('id') is not None:
            self.show(self.item)
        else:
            self.clear()
        self.status_text.set('Changes cancelled.')

    def confirm_decision(self):
        self.confirm_shared = True
        self.status_text.set('Click Save to keep this conclusion as your decision.')
        self.update_buttons()

    def save(self, on_success=None):
        if not self.dirty():
            return not self.busy
        if self.busy or not self.item:
            return False
        text = self.text.get('1.0', 'end-1c').strip()
        limit = 3500 if self.namespace == 'shared' else self.client.fact_limit
        if not 8 <= len(' '.join(text.split())) <= limit:
            self.status_text.set(f'A memory must contain between 8 and {limit} characters.')
            return False
        payload = {'action': 'create' if self.item['id'] is None else 'update', 'id': self.item['id'], 'version': self.item.get('version'), 'fact': text, 'context': self.categories[self.category.get()], 'enabled': self.enabled.get(), 'confirm': self.confirm_shared, 'entity': self.entity.get().strip(), 'property': self.properties[self.property.get()]}
        namespace = self.namespace
        self.status_text.set('Saving and updating the search data…' if namespace != 'shared' else 'Saving the shared decision…')
        def completed(result):
            self.saved(result)
            if on_success:
                on_success()
        self.run(lambda: self.client.mutate(namespace, payload), completed)
        return False  # Asynchronous: callers must not close or reload before completion.

    def saved(self, result):
        self.show(result['item'])
        self.pending_saved = result['item']
        self.refresh()

    def page(self, direction):
        if self.allow_leave():
            self.offset = max(0, self.offset + direction * 30)
            self.clear()
            self.refresh()

    def delete(self):
        if not self.item or self.busy or self.dirty():
            return
        if self.item['state'] == 'deleted':
            self.mutation('restore')
        else:
            self.pending_delete = True
            self.confirm_bar.pack(fill='x', pady=4, before=self.origin_button)

    def cancel_delete(self):
        self.pending_delete = False
        if hasattr(self, 'confirm_bar'):
            self.confirm_bar.pack_forget()

    def delete_confirmed(self):
        if self.pending_delete:
            self.cancel_delete()
            self.mutation('delete')

    def mutation(self, action):
        namespace = self.namespace
        payload = {'action': action, 'id': self.item['id'], 'version': self.item['version']}
        self.status_text.set('Updating…')
        self.run(lambda: self.client.mutate(namespace, payload), self.saved)
