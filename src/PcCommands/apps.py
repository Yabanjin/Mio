"""Applications installed on this computer, as the Start menu of Windows lists them: any program, from the Store or not.

An application of the list is kept as « shell:AppsFolder\\<its identifier> »: Windows opens it wherever it is installed."""
import ctypes
import os
import shutil
import time
import winreg
from ctypes import wintypes

import pc_commands as pc

FOLDER = 'shell:AppsFolder\\'
NOT_PROGRAMS = ('.chm', '.txt', '.pdf', '.htm', '.html', '.url', '.rtf', '.md')  # manuals and links also stand in the Start menu
REMOVERS = ('uninstall', 'desinstall')
BROWSERS = ('chrome.exe', 'firefox.exe', 'msedge.exe', 'opera.exe', 'brave.exe', 'vivaldi.exe')
KEPT_SECONDS = 60
_known = (float('-inf'), [])


def installed(fresh=False):
    """[(name, identifier)] of every application of the Start menu, in alphabetical order."""
    global _known
    if fresh or time.monotonic() - _known[0] > KEPT_SECONDS:
        found = {}
        for name, identifier in _start_menu():
            low = identifier.casefold()
            if name and not low.startswith(('http:', 'https:')) and not low.endswith(NOT_PROGRAMS) \
                    and not any(word in pc.normalize(name) for word in REMOVERS):
                found.setdefault(low, (name, identifier))
        _known = time.monotonic(), sorted(found.values(), key=lambda one: pc.normalize(one[0]))
    return _known[1]


def _start_menu():
    ole, shell, out = ctypes.WinDLL('ole32'), ctypes.WinDLL('shell32'), ctypes.POINTER(ctypes.c_void_p)
    ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    started, folder, items, found = ole.CoInitializeEx(None, 2) >= 0, ctypes.c_void_p(), ctypes.c_void_p(), []

    def text(item, kind):
        words = ctypes.c_void_p()
        try:
            pc._call(item, 5, kind, ctypes.byref(words), types=(ctypes.c_uint32, out))
            return ctypes.wstring_at(words)
        except OSError:
            return ''
        finally:
            ole.CoTaskMemFree(words)
    try:
        if shell.SHGetKnownFolderItem(ctypes.byref(pc._GUID('1E87508D-89C2-42F0-8A7E-645A0F50CA58')), 0, None,
                                      ctypes.byref(pc._GUID('43826D1E-E718-42EE-BC55-A1E261C37BFE')), ctypes.byref(folder)) < 0:
            return []
        pc._call(folder, 3, None, ctypes.byref(pc._GUID('94F60519-2850-4924-AA5A-D15E84868039')),
                 ctypes.byref(pc._GUID('70629033-E363-4A28-A567-0DB78006E6D7')), ctypes.byref(items), types=(ctypes.c_void_p,) * 3 + (out,))
        while True:
            item, count = ctypes.c_void_p(), wintypes.ULONG()
            pc._call(items, 3, 1, ctypes.byref(item), ctypes.byref(count), types=(wintypes.ULONG, out, ctypes.POINTER(wintypes.ULONG)))
            if not count.value:
                return found
            try:
                found.append((text(item, 0), text(item, 0x80018001)))  # name shown, identifier
            finally:
                pc._release(item)
    finally:
        pc._release(items, folder)
        if started:
            ole.CoUninitialize()


def identifier_of(item):
    """Identifier of the Start menu kept in the list, '' for a program given by its file."""
    target = item['target']
    return target[len(FOLDER):] if target.casefold().startswith(pc.STORE_APP) else ''


def _registered(program):
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            winreg.CloseKey(winreg.OpenKey(root, 'SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\' + program))
            return True
        except OSError:
            continue
    return False


def launch_target(item):
    """What Windows can open for this application, None when it is not installed. Its place may have changed since it was chosen."""
    target, identifier = os.path.expandvars(item['target']), identifier_of(item).casefold()
    if identifier:
        if any(one.casefold() == identifier for _name, one in installed()):
            return item['target']
    elif os.path.isabs(target):
        if os.path.exists(target):
            return target
    elif shutil.which(target) or _registered(target):
        return target
    words = set(pc.normalize(item['name']).split())
    same = [(len(name), one) for name, one in installed() if words and words <= set(pc.normalize(name).split())]
    return FOLDER + min(same)[1] if same else None


def window_identifier(window):
    """Identifier Windows gives to this window: its own, else that of its program."""
    class Key(ctypes.Structure):
        _fields_ = [('group', pc._GUID), ('number', ctypes.c_uint32)]

    class Value(ctypes.Structure):
        _fields_ = [('kind', ctypes.c_ushort), ('a', ctypes.c_ushort), ('b', ctypes.c_ushort), ('c', ctypes.c_ushort),
                    ('words', ctypes.c_void_p), ('d', ctypes.c_void_p)]
    ole, kernel, store, value = ctypes.WinDLL('ole32'), ctypes.WinDLL('kernel32'), ctypes.c_void_p(), Value()
    started = ole.CoInitializeEx(None, 2) >= 0
    try:
        if ctypes.WinDLL('shell32').SHGetPropertyStoreForWindow(wintypes.HWND(window), ctypes.byref(pc._GUID('886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99')), ctypes.byref(store)) >= 0:
            key = Key(pc._GUID('9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3'), 5)
            pc._call(store, 5, ctypes.byref(key), ctypes.byref(value), types=(ctypes.c_void_p, ctypes.c_void_p))
            if value.kind == 31 and value.words:
                return ctypes.wstring_at(value.words)
    except OSError:
        pass
    finally:
        ole.PropVariantClear(ctypes.byref(value))
        pc._release(store)
        if started:
            ole.CoUninitialize()
    pid = wintypes.DWORD()
    ctypes.WinDLL('user32').GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(pid))
    kernel.OpenProcess.restype, kernel.CloseHandle.argtypes = wintypes.HANDLE, [wintypes.HANDLE]
    kernel.GetApplicationUserModelId.argtypes = [wintypes.HANDLE, ctypes.POINTER(ctypes.c_uint32), wintypes.LPWSTR]
    process = kernel.OpenProcess(0x1000, False, pid.value)
    if not process:
        return ''
    try:
        size, words = ctypes.c_uint32(300), ctypes.create_unicode_buffer(300)
        return words.value if kernel.GetApplicationUserModelId(process, ctypes.byref(size), words) == 0 else ''
    finally:
        kernel.CloseHandle(process)
