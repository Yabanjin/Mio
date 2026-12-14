"""Settings-only styles using the technical log window's palette."""
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

BG, FG, FIELD = '#111827', '#eef2ff', '#090e18'


def apply_colors(root):
    style = ttk.Style(root)
    for kind in ('TFrame', 'TLabelframe', 'TLabel', 'TCheckbutton',
                 'TRadiobutton', 'TButton', 'TEntry', 'TCombobox', 'TSpinbox', 'TPanedwindow'):
        name = 'MioSettings.' + kind
        style.configure(name, background=BG, foreground=FG,
                        fieldbackground=FIELD, insertcolor=FG, font=('Segoe UI', 12))  # readable on large screens
        style.map(name, foreground=[('disabled', '#94a3b8')],
                  background=[('active', '#263449')],
                  fieldbackground=[('readonly', FIELD)])
    style.configure('MioSettings.TLabelframe.Label', background=BG, foreground=FG)
    # Windows native controls retain their light surfaces. Use dark text on
    # those surfaces, including readonly and disabled states.
    for kind in ('TButton', 'TCombobox', 'TEntry', 'TSpinbox'):
        name = 'MioSettings.' + kind
        style.configure(name, foreground='#111827', background='#dbe4f0',
                        fieldbackground='#f1f5f9', insertcolor='#111827')
        style.map(name, foreground=[('disabled', '#64748b'), ('!disabled', '#111827')],
                  background=[('active', '#cbd5e1'), ('!active', '#dbe4f0')],
                  fieldbackground=[('readonly', '#f1f5f9'), ('!readonly', '#f1f5f9')],
                  selectforeground=[('!disabled', '#ffffff')],
                  selectbackground=[('!disabled', '#335b85')])

    def visit(widget):
        kind = widget.winfo_class()
        if 'font' in widget.keys() and not getattr(widget, '_mio_font_enlarged', False):
            current = widget.cget('font')
            font = tkfont.Font(root=widget, font=current or 'TkDefaultFont')
            size = font.actual('size')
            widget.configure(font=(font.actual('family'),
                                   max(12, size + 2) if size > 0 else size - 2,
                                   font.actual('weight')))
            widget._mio_font_enlarged = True
        if kind in ('TFrame', 'TLabelframe', 'TLabel', 'TCheckbutton',
                    'TRadiobutton', 'TButton', 'TEntry', 'TCombobox', 'TSpinbox', 'TPanedwindow'):
            widget.configure(style='MioSettings.' + kind)
            if kind == 'TLabel':
                color = str(widget.cget('foreground'))
                if color.lower() in ('#475569', '#64748b', 'black', '#000000', '#94a3b8', '#9ca3af'):
                    widget.configure(foreground='#e5e7eb')  # explanations: light text on the dark background
                elif color.lower() in ('#c62828', '#a23b16'):
                    widget.configure(foreground='#ff7070')
        elif isinstance(widget, (tk.Text, tk.Listbox, tk.Entry)) and not isinstance(widget, ttk.Widget):
            widget.configure(bg=FIELD, fg='#f1f5f9',
                             selectbackground='#335b85', selectforeground='#ffffff')
            if isinstance(widget, (tk.Text, tk.Entry)):
                widget.configure(insertbackground=FG)
        elif isinstance(widget, (tk.Frame, tk.Canvas, tk.Toplevel)):
            widget.configure(bg=BG)
        for child in widget.winfo_children():
            visit(child)
    visit(root)
    # Interface language: translate the visible texts (English source, catalog in locales/).
    from i18n import translate_tree
    translate_tree(root)
