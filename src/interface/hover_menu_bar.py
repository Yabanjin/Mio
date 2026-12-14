"""Tab bar whose page lists unfold when the mouse hovers a tab.

Used by the Settings window instead of a permanent page list, so the settings
themselves get the full window width.

* Hovering (or clicking) a tab shows its pages in a list drawn inside the
  Settings window, anchored just below the tab. No separate floating window:
  screen coordinates differ with resolution and Windows zoom (4K at 150 %...),
  so a floating list could appear outside the window.
* Clicking a page calls ``on_pick(section, index)``.
* The list closes when the mouse leaves both the tab and the list, when a page
  is picked, or with Escape.
"""
import tkinter as tk
from i18n import tr

BG, FG, HOVER, ACTIVE = '#111827', '#eef2ff', '#263449', '#335b85'
CLOSE_DELAY_MS = 250  # grace period to move the mouse from the tab to its list


class HoverMenuBar(tk.Frame):
    def __init__(self, parent, sections, pages, on_pick):
        """``sections``: tab names; ``pages(section)``: page titles; ``on_pick(section, index)``."""
        super().__init__(parent, bg=BG)
        self.pages = pages
        self.on_pick = on_pick
        self.buttons = {}
        self.popup = None
        self.popup_section = None
        self.close_job = None
        self.current = None
        for section in sections:
            button = tk.Label(self, text=section, bg=BG, fg=FG, padx=9, pady=6, font=('Segoe UI', 10, 'bold'), cursor='hand2')
            button.bind('<Enter>', lambda _event, name=section: self.open(name))
            button.bind('<Button-1>', lambda _event, name=section: self.open(name))
            button.bind('<Leave>', lambda _event: self.schedule_close())
            self.buttons[section] = button
        self.winfo_toplevel().bind('<Escape>', lambda _event: self.close(), add='+')
        self.layout_width = None
        self.bind('<Configure>', self.reflow)
        self.reflow()

    def add_extra(self, name, widget):
        """A small control placed after the tabs (for example the EN / FR selector)."""
        self.buttons[name] = widget
        self.layout_width = None
        self.reflow()

    def reflow(self, _event=None):
        """Place the tabs left to right, starting a new row when the window is too narrow."""
        width = self.winfo_width() if self.winfo_width() > 1 else 10 ** 6
        if width == self.layout_width:
            return
        self.layout_width = width
        for row in getattr(self, 'rows', []):
            row.destroy()
        self.rows, used = [], width + 1
        extras = [button for name, button in self.buttons.items() if name.startswith('__')]
        reserved = sum(extra.winfo_reqwidth() for extra in extras)  # the first line keeps room for them
        for button in [b for b in self.buttons.values() if b not in extras]:
            needed = button.winfo_reqwidth()
            room = width - (reserved if len(self.rows) <= 1 else 0)
            if used + needed > room:  # start a new row of tabs
                self.rows.append(tk.Frame(self, bg=BG))
                self.rows[-1].pack(fill='x', anchor='w')
                used = 0
            button.pack(in_=self.rows[-1], side='left')
            button.lift(self.rows[-1])  # keep the tab drawn above its row frame
            used += needed
        for extra in extras:  # small controls at the end of the first line (right side)
            extra.pack(in_=self.rows[0], side='right')
            extra.lift(self.rows[0])

    def mark(self, section):
        """Highlight the tab of the page currently shown."""
        self.current = section
        for name, button in self.buttons.items():
            if not name.startswith('__'):  # extra controls keep their own colours
                button.configure(bg=ACTIVE if name == section else BG)

    def open(self, section):
        self.cancel_close()
        if self.popup is not None and self.popup_section == section:
            return
        self.close()
        tab = self.buttons[section]
        window = self.winfo_toplevel()
        # A frame inside the window, placed above its contents: always anchored to the tab.
        popup = tk.Frame(window, bg=HOVER, bd=0, highlightthickness=0)
        for index, title in enumerate(self.pages(section)):
            item = tk.Label(popup, text=tr(title), bg=BG, fg=FG, anchor='w', padx=14, pady=5, font=('Segoe UI', 10), cursor='hand2')
            item.pack(fill='x', padx=1, pady=(1 if index == 0 else 0, 1))
            item.bind('<Enter>', lambda _event, widget=item: (self.cancel_close(), widget.configure(bg=HOVER)))
            item.bind('<Leave>', lambda _event, widget=item: (widget.configure(bg=BG), self.schedule_close()))
            item.bind('<Button-1>', lambda _event, i=index: self.pick(section, i))
        popup.update_idletasks()
        # Below the tab, in window coordinates (differences of positions measured the same way,
        # so resolution and zoom cancel out); shifted left when it would pass the right edge.
        tab_x = tab.winfo_rootx() - window.winfo_rootx()
        tab_bottom = tab.winfo_rooty() - window.winfo_rooty() + tab.winfo_height()
        x = max(0, min(tab_x, window.winfo_width() - popup.winfo_reqwidth()))
        popup.place(in_=window, x=x, y=tab_bottom, anchor='nw')
        popup.lift()
        self.popup, self.popup_section = popup, section
        tab.configure(bg=HOVER)

    def pick(self, section, index):
        self.close()
        self.on_pick(section, index)

    def schedule_close(self):
        self.cancel_close()
        self.close_job = self.after(CLOSE_DELAY_MS, self.close_if_outside)

    def cancel_close(self):
        if self.close_job is not None:
            self.after_cancel(self.close_job)
            self.close_job = None

    def close_if_outside(self):
        """Close unless the mouse is over the open tab or its list."""
        self.close_job = None
        if self.popup is None:
            return
        widget = self.winfo_containing(*self.winfo_pointerxy())
        inside = widget is not None and (widget is self.buttons[self.popup_section]
                                         or str(widget).startswith(str(self.popup)))
        if not inside:
            self.close()

    def close(self):
        self.cancel_close()
        if self.popup is not None:
            self.popup.destroy()
            self.popup = None
            self.popup_section = None
        self.mark(self.current)
