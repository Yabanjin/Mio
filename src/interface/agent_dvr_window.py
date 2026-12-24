"""Optional, dedicated settings window; the RVC server remains independent."""
import os
import atexit
import subprocess
from pathlib import Path
from tkinter import ttk, BooleanVar, messagebox
from settings_store import ROOT, read, write
from i18n import tr

CONFIG = ROOT / 'settings/components/agent_dvr_window.json'
_window = None

def enabled():
    return bool(read(CONFIG).get('show_window', False)) if CONFIG.exists() else False

def apply(show=None):
    global _window
    if show is None and not read(ROOT / 'settings/modules.json').get('face_recognition', False):
        show = False
    if enabled() if show is None else show:
        if _window is not None and _window.poll() is None:
            return
        candidates = [Path(os.environ.get(key, '')) / 'Google/Chrome/Application/chrome.exe'
                      for key in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA')]
        browser = next((p for p in candidates if p.is_file()), None)
        if browser is None:
            raise RuntimeError('Google Chrome is required for the dedicated Agent DVR settings window.')
        _window = subprocess.Popen([str(browser), '--app=http://127.0.0.1:8090/',
            '--user-data-dir=' + str(ROOT / 'logs/details/chrome-reconnaissance-profile'),
            '--no-first-run', '--disable-background-mode'])
    else:
        from windows_processes import close_browser
        close_browser(ROOT / 'logs/details/chrome-reconnaissance-profile')
        _window = None

atexit.register(lambda: apply(False))

def panel(parent):
    box = ttk.LabelFrame(parent, text='Agent DVR window', padding=8)
    box.pack(fill='x', padx=8, pady=8)
    selected = BooleanVar(master=box, value=enabled())
    visibility_row = ttk.Frame(box)
    visibility_row.pack(fill='x')
    def save():
        write(CONFIG, {'show_window': selected.get()})
    def open_now():
        try:
            apply(True)
        except Exception as error:
            messagebox.showerror('Agent DVR', tr(str(error)), parent=box)
    ttk.Checkbutton(visibility_row, text='Show Agent DVR settings window',
                    variable=selected, command=save).pack(side='left')
    open_row = ttk.Frame(box)
    open_row.pack(fill='x', pady=5)
    ttk.Button(open_row, text='Open Agent DVR settings', command=open_now).pack(side='left')
    ttk.Label(box, text='Start Mio and wait for it to load\nbefore changing Agent DVR settings.\n'
              'Do not use the X button to close the settings window.\n'
              'Click Reload Mio to apply settings and close this window.',
              foreground='#a23b16', font=('Segoe UI', 10, 'bold'),
              wraplength=280).pack(anchor='w', fill='x', pady=(2, 4))
    ttk.Label(box, text='The checkbox controls window visibility when Mio starts and saves automatically.\n'
              'The camera service keeps running.',
              wraplength=260).pack(anchor='w', fill='x', pady=(2, 4))

