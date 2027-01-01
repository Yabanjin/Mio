"""The window comes back where the user left it: screen, position, size, maximized or not.

Saved as soon as the window has been moved, so even a forced closing keeps it. With nothing saved, a damaged file or the screen
unplugged, the window opens as usual; the saved place is kept for the day the screen is back."""
import ctypes
import json
import os
import re
from ctypes import wintypes

from settings_store import ROOT

FILE = ROOT / 'settings/window-place.json'
WAIT_MS = 500  # after the last movement
GEOMETRY = re.compile(r'(\d+)x(\d+)\+(-?\d+)\+(-?\d+)')


def reachable(x, y, width):
    """True when the title bar is on a screen plugged in now."""
    user = ctypes.WinDLL('user32')
    user.MonitorFromRect.restype, user.MonitorFromRect.argtypes = ctypes.c_void_p, [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
    return bool(user.MonitorFromRect(ctypes.byref(wintypes.RECT(x + 30, y + 5, x + max(60, width - 30), y + 25)), 0))


class WindowPlace:
    def __init__(self, root, file=FILE):
        self.root, self.file = root, file
        self.timer, self.saved = None, None

    def restore(self):
        try:
            place = json.loads(self.file.read_text(encoding='utf-8'))
            width, height, x, y = (int(place[key]) for key in ('width', 'height', 'x', 'y'))
            least_width, least_height = self.root.minsize()
            if reachable(x, y, width):
                self.root.geometry(f'{max(width, least_width)}x{max(height, least_height)}+{x}+{y}')
                if place.get('maximized') is True:
                    self.root.update_idletasks()  # on its screen first: Windows maximizes it there
                    self.root.state('zoomed')
                self.saved = place
        except (OSError, ValueError, KeyError, TypeError):
            pass  # usual opening
        self.root.after(1500, self.follow)  # the opening itself is not a movement of the user

    def follow(self):
        self.root.bind('<Configure>', self.moved, add='+')

    def moved(self, event):
        if event.widget is self.root:
            if self.timer is not None:
                self.root.after_cancel(self.timer)
            self.timer = self.root.after(WAIT_MS, self.save)

    def save(self):
        self.timer = None
        state, found = self.root.state(), GEOMETRY.fullmatch(self.root.geometry())
        if state not in ('normal', 'zoomed') or not found:
            return  # minimized: the last visible place stays
        width, height, x, y = map(int, found.groups())
        place = {'width': width, 'height': height, 'x': x, 'y': y, 'maximized': state == 'zoomed'}
        if state == 'zoomed':  # keep a size to come back to, on the same screen
            before = self.saved or {}
            place.update(width=before.get('width', 626), height=before.get('height', 600), x=self.root.winfo_rootx() + 40, y=self.root.winfo_rooty() + 40)
        if place == self.saved:
            return
        try:
            part = self.file.with_suffix('.tmp')
            part.write_text(json.dumps(place) + '\n', encoding='utf-8')
            os.replace(part, self.file)
            self.saved = place
        except OSError:
            pass  # never in the way of the window
