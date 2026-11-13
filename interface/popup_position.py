"""Keep settings navigation inside its owning window on mixed-DPI desktops."""
import tkinter as tk
from tkinter import ttk


def bind_menu(combo):
    """Use a child list, avoiding native popup screen-coordinate conversions."""
    owner = combo.winfo_toplevel()
    panel = None

    def close(event=None, restore=False):
        nonlocal panel
        if panel is not None:
            panel.destroy()
            panel = None
            combo.state(['!pressed'])
            if restore:
                combo.focus_set()
        return 'break'

    def show(event=None):
        nonlocal panel
        if combo.instate(['disabled']):
            return 'break'
        if panel is not None:
            return close(restore=True)
        owner.update_idletasks()
        values = combo.cget('values')
        if not values:
            return 'break'
        panel = tk.Frame(owner, bd=1, relief='solid', bg='#64748b')
        combo._mio_menu_panel = panel
        items = tk.Listbox(panel, exportselection=False, activestyle='none',
                           font=combo.cget('font'), height=min(10, len(values)),
                           bg='#f1f5f9', fg='#111827', selectbackground='#335b85',
                           selectforeground='#ffffff', borderwidth=0, highlightthickness=0)
        scroll = ttk.Scrollbar(panel, command=items.yview, takefocus=False)
        scroll.pack(side='right', fill='y')
        items.pack(side='left', fill='both', expand=True)
        items.configure(yscrollcommand=scroll.set)
        for value in values:
            items.insert('end', value)
        index = combo.current()
        if index >= 0:
            items.selection_set(index)
            items.activate(index)
            items.see(index)
        panel.update_idletasks()
        # Sum client offsets only: all widgets share the owner's DPI space.
        x = y = 0
        widget = combo
        while widget is not owner:
            x += widget.winfo_x()
            y += widget.winfo_y()
            widget = widget.master
        height = min(panel.winfo_reqheight(), owner.winfo_height())
        below = y + combo.winfo_height()
        top = below if below + height <= owner.winfo_height() else max(0, y-height)
        width = min(combo.winfo_width(), owner.winfo_width())
        panel.place(x=min(x, owner.winfo_width()-width), y=top, width=width, height=height)
        panel.lift()
        combo.state(['pressed'])

        def choose(event=None):
            selection = items.curselection()
            if selection:
                combo.current(selection[0])
                close(restore=True)
                combo.event_generate('<<ComboboxSelected>>')
            return 'break'

        def focus_changed(event=None):
            def check():
                if panel is None:
                    return
                focused = owner.focus_get()
                if focused is None or not str(focused).startswith(str(panel)+'.'):
                    close()
            owner.after_idle(check)

        items.bind('<ButtonRelease-1>', choose)
        items.bind('<Return>', choose)
        items.bind('<KP_Enter>', choose)
        items.bind('<Escape>', lambda event: close(restore=True))
        items.bind('<FocusOut>', focus_changed)
        items.focus_set()
        return 'break'

    for sequence in ('<Button-1>', '<Down>', '<Alt-Down>', '<space>', '<Return>'):
        combo.bind(sequence, show)
    combo.bind('<Escape>', lambda event: close(restore=True))
    owner.bind('<Configure>', lambda event: close() if event.widget is owner else None, add='+')
    combo._mio_open_menu = show
