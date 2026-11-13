"""Hide only the bundled VC GUI; do not close it or terminate its server."""
import ctypes
from ctypes import wintypes
from settings_store import ROOT

def hide():
    from settings_store import APPLICATION, read
    import os
    from pathlib import Path
    service = next((item for item in read(APPLICATION).get('external_services', []) if item.get('name') == 'VoiceChanger'), {})
    executable = service.get('executable', '')
    if not executable:
        return
    path = Path(os.path.expandvars(executable))
    path = path if path.is_absolute() else ROOT / path
    set_visible(path.resolve().parent / '_internal/native_client/voice-changer-native-client.exe', False)

def set_visible(executable, visible):
    user = ctypes.WinDLL('user32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    expected = str(executable).casefold()
    found = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    @callback_type
    def visit(window, _):
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(window, ctypes.byref(pid))
        handle = kernel.OpenProcess(0x1000, False, pid.value)
        if handle:
            try:
                size = wintypes.DWORD(32768)
                path = ctypes.create_unicode_buffer(size.value)
                if kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)) and path.value.casefold() == expected:
                    found.append(window)
                    user.ShowWindow(window, 9 if visible else 0)
            finally:
                kernel.CloseHandle(handle)
        return True
    user.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    user.EnumWindows(visit, 0)
    return bool(found)
