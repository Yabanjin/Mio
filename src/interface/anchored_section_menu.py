"""Section selector whose list is a child of the settings window, not an OS popup."""
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont


class AnchoredSectionMenu(ttk.Frame):
    # Fixed width (about one LM Studio model name) so the ▾ button stays next to the text instead of
    # far to the right of a stretched field; a longer value is cut at the end, the open list shows it whole.
    WIDTH = 40

    def __init__(self, parent, textvariable=None, values=(), width=WIDTH, state='readonly', shown=str):
        """shown: text on screen for a value, for example its translation; the variable keeps the value itself."""
        super().__init__(parent)
        width = min(width, self.WIDTH)
        self.variable = textvariable if textvariable is not None else tk.StringVar(master=self)
        self.values = tuple(values)
        self.shown = shown
        self.text = tk.StringVar(self, value=shown(self.variable.get()))
        self.follow = self.variable.trace_add('write', lambda *_: self.text.set(self.shown(self.variable.get())))
        self.selection_state = state
        self.popup = None
        self.items = None
        self.handlers = []
        self.pending_layout = None
        self.top = self.winfo_toplevel()
        self.columnconfigure(0, weight=1)
        self.entry = ttk.Entry(self, textvariable=self.text, state='readonly', width=width)
        self.entry.grid(row=0, column=0, sticky='ew')
        self.arrow = ttk.Button(self, text='▾', width=3, command=self.toggle)
        self.arrow.grid(row=0, column=1, sticky='ns')
        self.entry.bind('<Button-1>', self.toggle)
        for widget in (self.entry, self.arrow):
            for sequence in ('<Down>', '<Up>', '<Alt-Down>', '<space>'):
                widget.bind(sequence, self.open)
            widget.bind('<Escape>', self.cancel)
        self.bind('<Destroy>', self.destroyed, add='+')
        self.configure(state=state)

    def pack(self, cnf=None, **kwargs):
        """Never stretched across the page: kept at its fixed width, on the left."""
        kwargs.pop('fill', None)
        kwargs.pop('expand', None)
        kwargs.setdefault('anchor', 'w')
        return super().pack(cnf or {}, **kwargs)

    pack_configure = pack

    def grid(self, cnf=None, **kwargs):
        """In a table too: fixed width, aligned left."""
        if 'sticky' in kwargs:
            kwargs['sticky'] = 'w'
        return super().grid(cnf or {}, **kwargs)

    grid_configure = grid

    def configure(self, cnf=None, **kwargs):
        options = dict(cnf or {})
        options.update(kwargs)
        if 'values' in options:
            self.close_list()
            self.values = tuple(options.pop('values'))
        if 'state' in options:
            self.selection_state = options.pop('state')
            disabled = self.selection_state == 'disabled'
            self.entry.configure(state='disabled' if disabled else 'readonly')
            self.arrow.configure(state='disabled' if disabled else 'normal')
            if disabled:
                self.close_list()
        if 'width' in options:
            self.entry.configure(width=options.pop('width'))
        return super().configure(**options)

    config = configure

    def set(self, value):
        self.variable.set(value)

    def current(self, index=None):
        if index is None:
            try:
                return self.values.index(self.variable.get())
            except ValueError:
                return -1
        self.variable.set(self.values[index])

    def get(self):
        return self.variable.get()

    def toggle(self, event=None):
        if self.popup is None:
            return self.open(event)
        return self.cancel(event)

    def open(self, event=None):
        if self.selection_state == 'disabled' or self.popup is not None or not self.values:
            return 'break'
        previous = getattr(self.top, '_mio_open_dropdown', None)
        if previous is not None and previous is not self:
            previous.close_list()
        self.top._mio_open_dropdown = self
        self.popup = tk.Frame(self.top, background='#77849a', borderwidth=1)
        self.items = tk.Listbox(self.popup, exportselection=False, activestyle='dotbox',
                                background='#101827', foreground='#eef2ff',
                                selectbackground='#365d88', selectforeground='white',
                                font=self.entry.cget('font') or 'TkTextFont', highlightthickness=0, borderwidth=0)
        self.items._mio_popup_list = True
        scrollbar = ttk.Scrollbar(self.popup, command=self.items.yview)
        self.items.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right', fill='y')
        self.items.pack(side='left', fill='both', expand=True)
        for value in self.values:
            self.items.insert('end', self.shown(value))
        index = max(0, self.current())
        self.items.selection_set(index)
        self.items.activate(index)
        self.items.see(index)
        self.items.bind('<ButtonRelease-1>', self.choose)
        self.items.bind('<Return>', self.choose)
        self.items.bind('<KP_Enter>', self.choose)
        self.items.bind('<Escape>', self.cancel)
        self.items.bind('<Tab>', self.tab)
        self.items.bind('<MouseWheel>', self.wheel)
        for sequence, callback in (('<Button-1>', self.outside), ('<Configure>', self.schedule_layout),
                                   ('<FocusOut>', self.focus_out), ('<Unmap>', self.unmapped)):
            binding = self.top.bind(sequence, callback, add='+')
            self.handlers.append((sequence, binding))
        self.layout()
        self.items.focus_set()
        return 'break'

    def layout(self):
        self.pending_layout = None
        if self.popup is None:
            return
        # All positions are parent-relative Tk client coordinates. No desktop
        # coordinates, Windows DPI multiplier, separate Toplevel or native popdown.
        x = y = 0
        ancestor = self
        while ancestor is not self.top:
            x += ancestor.winfo_x()
            y += ancestor.winfo_y()
            ancestor = ancestor.master
        client_width = self.top.winfo_width()
        client_height = self.top.winfo_height()
        width = min(self.winfo_width(), max(1, client_width - 8))
        x = min(max(4, x), max(4, client_width - width - 4))
        below = y + self.winfo_height()
        available_below = max(0, client_height - below - 4)
        available_above = max(0, y - 4)
        row_height = tkfont.Font(root=self, font=self.items.cget('font')).metrics('linespace') + 4
        wanted_height = min(10, len(self.values)) * row_height + 4
        if available_below >= min(wanted_height, row_height * 3) or available_below >= available_above:
            height = max(1, min(wanted_height, available_below))
            popup_y = min(below, max(0, client_height - height))
        else:
            height = max(1, min(wanted_height, available_above))
            popup_y = max(0, y - height)
        self.popup.place(x=x, y=popup_y, width=width, height=height)
        self.popup.lift()

    def schedule_layout(self, event):
        if self.popup is None:
            return
        ancestor = self
        while ancestor is not None and ancestor is not event.widget:
            ancestor = getattr(ancestor, 'master', None)
        if ancestor is None:
            return
        if self.pending_layout is None:
            self.pending_layout = self.after_idle(self.layout)

    def belongs(self, widget):
        while widget is not None:
            if widget in (self, self.popup):
                return True
            widget = getattr(widget, 'master', None)
        return False

    def outside(self, event):
        if not self.belongs(event.widget):
            self.close_list()

    def focus_out(self, event):
        # Focus moves entry -> list inside the same window; only close when it leaves.
        if self.popup is not None:
            self.after_idle(self.check_focus)

    def check_focus(self):
        if self.popup is not None and not self.belongs(self.focus_get()):
            self.close_list()

    def unmapped(self, event):
        ancestor = self
        while ancestor is not None:
            if event.widget is ancestor:
                self.close_list()
                break
            ancestor = getattr(ancestor, 'master', None)

    def wheel(self, event):
        self.items.yview_scroll(-1 if event.delta > 0 else 1, 'units')
        return 'break'

    def choose(self, event=None):
        if self.items is None:
            return 'break'
        selected = self.items.curselection()
        if selected:
            self.current(selected[0])
            self.close_list()
            self.entry.focus_set()
            self.event_generate('<<ComboboxSelected>>')
        return 'break'

    def cancel(self, event=None):
        self.close_list()
        self.entry.focus_set()
        return 'break'

    def tab(self, event):
        next_widget = self.arrow.tk_focusNext()
        self.close_list()
        next_widget.focus_set()
        return 'break'

    def close_list(self):
        if getattr(self.top, '_mio_open_dropdown', None) is self:
            self.top._mio_open_dropdown = None
        if self.pending_layout is not None:
            self.after_cancel(self.pending_layout)
            self.pending_layout = None
        for sequence, binding in self.handlers:
            self.top.unbind(sequence, binding)
        self.handlers.clear()
        popup, self.popup, self.items = self.popup, None, None
        if popup is not None:
            popup.destroy()

    def destroyed(self, event):
        if event.widget is self:
            self.variable.trace_remove('write', self.follow)
            self.close_list()
