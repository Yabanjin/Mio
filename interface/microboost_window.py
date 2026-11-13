"""MicroBoost window preference, independent of microphone activation."""
import os
from pathlib import Path
from tkinter import ttk, BooleanVar, messagebox
from settings_store import ROOT, read, write
from native_voice_window import set_visible

CONFIG = ROOT / 'settings/components/microboost_window.json'

def enabled():
    return bool(read(CONFIG).get('show_window', False)) if CONFIG.exists() else False

def apply(show=None):
    from settings_store import APPLICATION
    config = next((tool for tool in read(APPLICATION).get('startup_tools', []) if tool.get('name') == 'MicroBoost'), {})
    if show is None:
        from module_settings import load_modules
        if not load_modules(ROOT)['voice_input'] or not config.get('enabled', False):
            show = False
    if not config.get('executable'):
        return False
    path = Path(os.path.expandvars(config['executable']))
    path = (path if path.is_absolute() else ROOT / path).resolve()
    return set_visible(path, enabled() if show is None else show)

def panel(parent):
    box = ttk.LabelFrame(parent, text='MicroBoost settings window', padding=8)
    box.pack(fill='x', pady=6)
    selected = BooleanVar(master=box, value=enabled())
    visibility_row = ttk.Frame(box)
    visibility_row.pack(fill='x')
    ttk.Checkbutton(visibility_row, text='Show MicroBoost window when Mio starts', variable=selected,
        command=lambda: write(CONFIG, {'show_window': selected.get()})).pack(side='left')
    def open_now():
        try:
            if not apply(True):
                messagebox.showinfo('MicroBoost', 'Enable Launch MicroBoost with Mio, save, then start Mio first.', parent=box)
        except Exception as error:
            messagebox.showerror('MicroBoost', str(error), parent=box)
    row = ttk.Frame(box)
    row.pack(fill='x', pady=4)
    ttk.Button(row, text='Open MicroBoost settings', command=open_now).pack(side='left')
    ttk.Label(row, text='Start Mio and wait for it to load\nbefore changing MicroBoost settings.\n'
              'Do not use the X button to close the settings window.\n'
              'Click Reload Mio to apply settings and close this window.',
              foreground='#c62828', font=('Segoe UI', 10, 'bold'),
              wraplength=280).pack(side='left', padx=(10, 0))
    ttk.Label(visibility_row, text='The checkbox controls window visibility when Mio starts and saves automatically.\n'
              'MicroBoost keeps processing audio. Its gain and routing are configured in its own window.',
              wraplength=260).pack(side='left', padx=12)
