"""Optional camera utility; Agent DVR itself remains independent."""
import os
import sys
from pathlib import Path
from settings_store import ROOT, read, write

CONFIG = ROOT / 'settings/components/insta360_window.json'

def enabled():
    return bool(read(CONFIG).get('launch_with_mio', True)) if CONFIG.exists() else True

def launch_allowed():
    return bool(read(ROOT / 'settings/modules.json').get('face_recognition', False)) and enabled()

def apply(show=None):
    if launch_allowed():
        from native_voice_window import set_visible
        set_visible(Path(os.environ['ProgramFiles']) /
                    'Insta360 Link Controller/Insta360 Link Controller.exe', False)

def panel(parent):
    from tkinter import BooleanVar, ttk
    box = ttk.LabelFrame(parent, text='Camera software', padding=8)
    box.pack(fill='x', padx=8, pady=8)
    selected = BooleanVar(master=box, value=enabled())
    row = ttk.Frame(box)
    row.pack(fill='x')
    ttk.Checkbutton(row, text='Launch Insta360\nLink Controller with Mio',
        variable=selected, command=lambda: write(CONFIG, {'launch_with_mio': selected.get()})).pack(side='left')
    ttk.Label(box, text='If you do not use Insta360 software, disable its launch here and select '
              'your camera directly in Agent DVR camera setup.',
              foreground='#ff7070', wraplength=280, font=('Segoe UI', 10, 'bold')).pack(anchor='w', fill='x', pady=(2, 4))
    ttk.Label(box, text='Saved automatically. Applies at the next Start or Restart with selected modules. '
              'Turning the camera module off in General also disables Insta360 startup. '
              'An already running controller is not stopped.',
              wraplength=480).pack(anchor='w')

if __name__ == '__main__':
    if '--enabled' in sys.argv:
        sys.exit(0 if launch_allowed() else 2)
