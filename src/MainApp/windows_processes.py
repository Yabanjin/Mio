"""Look at the programs running in Windows and at their windows, through the Windows API only.

Nothing here starts a console or a script: Mio needs these answers before starting a session (is another
one running?), to close the settings windows she opened, and to open LM Studio minimized.
"""
import ctypes
import os
import subprocess
import threading
import time
from ctypes import wintypes
from pathlib import Path

_QUERY_LIMITED = 0x1000  # PROCESS_QUERY_LIMITED_INFORMATION
_COMMAND_LINE = 60       # ProcessCommandLineInformation (Windows 8.1 and later)
MINIMIZED = 7            # window state, without taking the keyboard from the program in use


class _Entry(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('usage', wintypes.DWORD), ('pid', wintypes.DWORD),
                ('heap', ctypes.c_size_t), ('module', wintypes.DWORD), ('threads', wintypes.DWORD),
                ('parent', wintypes.DWORD), ('priority', wintypes.LONG), ('flags', wintypes.DWORD),
                ('name', wintypes.WCHAR * 260)]


class _Text(ctypes.Structure):  # UNICODE_STRING
    _fields_ = [('length', wintypes.USHORT), ('maximum', wintypes.USHORT), ('buffer', ctypes.c_void_p)]


def _kernel():
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    api.Process32FirstW.argtypes = api.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Entry)]
    api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    api.OpenProcess.restype = wintypes.HANDLE
    api.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                               ctypes.POINTER(wintypes.DWORD)]
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    return api


def _command_line(handle):
    api = ctypes.WinDLL('ntdll')
    api.NtQueryInformationProcess.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG,
                                              ctypes.POINTER(wintypes.ULONG)]
    needed = wintypes.ULONG()
    api.NtQueryInformationProcess(handle, _COMMAND_LINE, None, 0, ctypes.byref(needed))
    if not needed.value:
        return ''
    data = ctypes.create_string_buffer(needed.value)
    if api.NtQueryInformationProcess(handle, _COMMAND_LINE, data, needed, ctypes.byref(needed)):
        return ''
    text = _Text.from_buffer(data)
    return ctypes.wstring_at(text.buffer, text.length // 2) if text.buffer else ''


def processes(names=None):
    """[(pid, program path, command line)] of the running programs this user can see, optionally by file name."""
    wanted = {name.casefold() for name in names} if names else None
    api, rows = _kernel(), []
    snapshot = api.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
    entry = _Entry(size=ctypes.sizeof(_Entry))
    try:
        more = api.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if wanted is None or entry.name.casefold() in wanted:
                handle = api.OpenProcess(_QUERY_LIMITED, False, entry.pid)
                if handle:
                    try:
                        size = wintypes.DWORD(32768)
                        path = ctypes.create_unicode_buffer(size.value)
                        found = api.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
                        rows.append((entry.pid, path.value if found else entry.name, _command_line(handle)))
                    finally:
                        api.CloseHandle(handle)
            more = api.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        api.CloseHandle(snapshot)
    return rows


def running(executable):
    """Process numbers of the programs started from this exact file."""
    expected = os.path.normcase(str(executable))
    return [pid for pid, path, _ in processes([Path(executable).name]) if os.path.normcase(path) == expected]


def end_script(script):
    """End the Python processes that run this exact script: what an interrupted shutdown left behind."""
    expected = os.path.normcase(str(script))
    for pid, _, line in processes(['python.exe', 'pythonw.exe']):
        if pid != os.getpid() and expected in os.path.normcase(line):
            subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def close_browser(profile):
    """Close the browser window opened by Mio with this dedicated profile; no other browser window is touched."""
    wanted = os.path.normcase(str(profile))
    for pid, _, line in processes(['msedge.exe', 'chrome.exe']):
        if wanted in os.path.normcase(line) and '--type=' not in line:
            subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def installed_program(name, executable):
    """Path of a program found in the Windows list of installed applications, or None."""
    import winreg
    key = r'Software\Microsoft\Windows\CurrentVersion\Uninstall'
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, key) as programs:
                names = [winreg.EnumKey(programs, index) for index in range(winreg.QueryInfoKey(programs)[0])]
                for entry_name in names:
                    with winreg.OpenKey(programs, entry_name) as entry:
                        values = {}
                        for field in ('DisplayName', 'InstallLocation', 'DisplayIcon'):
                            try:
                                values[field] = str(winreg.QueryValueEx(entry, field)[0])
                            except OSError:
                                values[field] = ''
                    if not values['DisplayName'].casefold().startswith(name.casefold()):
                        continue
                    # Some installers only register an icon: the program stands next to it.
                    folders = [values['InstallLocation'], os.path.dirname(values['DisplayIcon'].strip('"'))]
                    for folder in filter(None, folders):
                        if (Path(folder) / executable).is_file():
                            return Path(folder) / executable
        except OSError:
            continue
    return None


def open_windows(pids):
    """Handles of the visible windows of these processes: (all, those not minimized)."""
    user = ctypes.WinDLL('user32', use_last_error=True)
    callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = [callback, wintypes.LPARAM]
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.IsWindowVisible.argtypes = user.IsIconic.argtypes = [wintypes.HWND]
    pids, every, large = set(pids), [], []

    @callback
    def visit(window, _):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(window, ctypes.byref(owner))
        if owner.value in pids and user.IsWindowVisible(window):
            every.append(window)
            if not user.IsIconic(window):
                large.append(window)
        return True

    user.EnumWindows(visit, 0)
    return every, large


class LmStudio:
    """LM Studio, opened if needed and kept minimized while Mio uses it:  ``with LmStudio() as app: app.open()``.

    It restores its own window while it starts or loads a model; the window is minimized again until the end of the
    block. A window the user already had open on the screen is left alone."""

    QUIET = 3  # seconds watched after the end of the block

    def __init__(self):
        self.path = installed_program('LM Studio', 'LM Studio.exe')
        if self.path is None:
            raise RuntimeError('LM Studio is not installed. Install it, or choose another engine on Mio’s page.')
        self.finished = threading.Event()
        self.watcher = None

    def __enter__(self):
        if not open_windows(running(self.path))[1]:
            self.watcher = threading.Thread(target=self.keep_minimized, daemon=True, name='LM-Studio-Window')
            self.watcher.start()
        return self

    def __exit__(self, *_):
        self.finished.set()
        if self.watcher is not None:
            self.watcher.join()

    def keep_minimized(self):
        user = ctypes.WinDLL('user32', use_last_error=True)
        user.ShowWindowAsync.argtypes = [wintypes.HWND, ctypes.c_int]
        pids, looked, end = [], 0.0, None
        while end is None or time.monotonic() < end:
            if time.monotonic() - looked > 0.5:
                pids, looked = running(self.path), time.monotonic()
            for window in open_windows(pids)[1]:
                user.ShowWindowAsync(window, MINIMIZED)
            if end is None and self.finished.is_set():
                end = time.monotonic() + self.QUIET
            time.sleep(0.05)

    def open(self, timeout=30):
        """Nothing when it already runs: starting it again would only bring its window to the front."""
        if running(self.path):
            return
        start = subprocess.STARTUPINFO()
        start.dwFlags = subprocess.STARTF_USESHOWWINDOW
        start.wShowWindow = MINIMIZED
        subprocess.Popen([str(self.path)], cwd=self.path.parent, startupinfo=start, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.monotonic() + timeout
        while not open_windows(running(self.path))[0]:  # its window must exist before a model is loaded
            if time.monotonic() > deadline:
                raise RuntimeError('LM Studio did not open its window in time. Open it once, then start Mio again.')
            time.sleep(0.25)
        time.sleep(2)
