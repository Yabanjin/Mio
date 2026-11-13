"""Optional camera utility; Agent DVR itself remains independent."""
import os
import sys
from pathlib import Path
from settings_store import ROOT, APPLICATION, read, write

def tool_settings():
    return next((tool for tool in read(APPLICATION).get('startup_tools', [])
                 if tool.get('name') == 'Insta360 Link Controller'), {})

def enabled():
    return bool(tool_settings().get('enabled', False))

def save_enabled(value):
    config = read(APPLICATION)
    tool = next((item for item in config.get('startup_tools', [])
                 if item.get('name') == 'Insta360 Link Controller'), None)
    if tool is None:
        tool = {'name': 'Insta360 Link Controller', 'executable': '', 'arguments': []}
        config.setdefault('startup_tools', []).append(tool)
    tool['enabled'] = value
    if value and not tool.get('executable'):
        tool['executable'] = str(Path(os.environ['ProgramFiles']) /
                                'Insta360 Link Controller/Insta360 Link Controller.exe')
    write(APPLICATION, config)

def launch_allowed():
    return bool(read(ROOT / 'settings/modules.json').get('face_recognition', False)) and enabled()

def apply(show=None):
    if launch_allowed():
        from native_voice_window import set_visible
        executable = tool_settings().get('executable')
        if executable:
            set_visible((ROOT / os.path.expandvars(executable)).resolve(), False)

def panel(parent):
    from tkinter import BooleanVar, ttk
    box = ttk.LabelFrame(parent, text='Camera software', padding=8)
    box.pack(fill='x', padx=8, pady=8)
    selected = BooleanVar(master=box, value=enabled())
    row = ttk.Frame(box)
    row.pack(fill='x')
    ttk.Checkbutton(row, text='Launch Insta360\nLink Controller with Mio',
        variable=selected, command=lambda: save_enabled(selected.get())).pack(side='left')
    ttk.Label(row, text='If you do not use Insta360 software, disable its launch here and select '
              'your camera directly in Agent DVR camera setup.',
              foreground='#ff7070', wraplength=280, font=('Segoe UI', 10, 'bold')).pack(side='left', padx=12, pady=5)
    ttk.Label(box, text='Saved automatically. Applies at the next Start or Restart with selected modules. '
              'Turning the camera module off in General also disables Insta360 startup. '
              'An already running controller is not stopped.',
              wraplength=480).pack(anchor='w')

if __name__ == '__main__':
    if '--enabled' in sys.argv:
        sys.exit(0 if launch_allowed() else 2)
