"""Optional, dedicated settings window; the RVC server remains independent."""
import os
import atexit
import subprocess
from pathlib import Path
from tkinter import ttk, BooleanVar, messagebox
from settings_store import ROOT, read, write

CONFIG = ROOT / 'settings/components/voice_changer_window.json'
_window = None

def enabled():
    return bool(read(CONFIG).get('show_window', False)) if CONFIG.exists() else False

def apply(show=None):
    global _window
    if show is None:
        from module_settings import load_modules
        if not load_modules(ROOT)['voice_changer']:
            show = False
    from native_voice_window import hide
    hide()
    if enabled() if show is None else show:
        if _window is not None and _window.poll() is None:
            return
        candidates = [Path(os.environ.get(key, '')) / 'Microsoft/Edge/Application/msedge.exe'
                      for key in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA')]
        browser = next((p for p in candidates if p.is_file()), None)
        if browser is None:
            raise RuntimeError('Microsoft Edge is required for the dedicated Voice Changer settings window.')
        from urllib.parse import urlsplit
        endpoint = urlsplit(read(ROOT / 'settings/components/voice_changer.json')['configuration_url'])
        if endpoint.scheme not in ('http', 'https') or not endpoint.netloc:
            raise ValueError('Configure a valid module HTTP URL first.')
        url = endpoint.scheme + '://' + endpoint.netloc + '/'
        _window = subprocess.Popen([str(browser), '--app=' + url,
            '--user-data-dir=' + str(ROOT / 'data/window-profiles/voice_changer'),
            '--no-first-run', '--disable-background-mode'])
    else:
        result = subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass',
            '-File', str(ROOT / 'interface/Close-ModuleWindow.ps1'),
            '-Profile', str(ROOT / 'data/window-profiles/voice_changer')],
            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            raise RuntimeError('Could not close Voice Changer settings: ' + result.stderr.decode(errors='replace'))
        _window = None

atexit.register(lambda: apply(False))

def panel(parent):
    box = ttk.LabelFrame(parent, text='Voice Changer window', padding=8)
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
            messagebox.showerror('Voice Changer', str(error), parent=box)
    ttk.Checkbutton(visibility_row, text='Show Voice Changer settings window',
                    variable=selected, command=save).pack(side='left')
    open_row = ttk.Frame(box)
    open_row.pack(fill='x', pady=5)
    ttk.Button(open_row, text='Open Voice Changer settings', command=open_now).pack(side='left')
    ttk.Label(open_row, text='Start Mio and wait for it to load\nbefore changing Voice Changer settings.\n'
              'Do not use the X button to close the settings window.\n'
              'Click Reload Mio to apply settings and close this window.',
              foreground='#a23b16', font=('Segoe UI', 10, 'bold'),
              wraplength=280).pack(side='left', padx=(10, 0))
    ttk.Label(visibility_row, text='The checkbox controls window visibility when Mio starts and saves automatically.\n'
              'The voice conversion server keeps running.',
              wraplength=260).pack(side='left', padx=12)

