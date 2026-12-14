"""Name and icon of this process in the Windows volume mixer (otherwise "Python"). Windows API only, no dependency."""
import ctypes
import logging
import os
import sys
import threading
import uuid

ENUMERATOR_CLASS = 'BCDE0395-E52F-467C-8E3D-C4579291692E'
ENUMERATOR = 'A95664D2-9614-4F35-A746-DE8DB63617E6'
SESSION_MANAGER = '77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F'
SESSION_CONTROL = 'BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D'
_warned = False


def _guid(text):
    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _call(pointer, index, *arguments):
    """Call one COM method by its position; raises OSError on failure."""
    table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    types = [type(argument) if isinstance(argument, ctypes._SimpleCData) else ctypes.c_void_p for argument in arguments]
    method = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *types)(table[index])
    return method(pointer, *(argument if isinstance(argument, ctypes._SimpleCData) else ctypes.cast(argument, ctypes.c_void_p)
                             for argument in arguments))


def _release(pointer):
    if pointer:
        table = ctypes.cast(pointer, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(pointer)


def _get(pointer, index, *arguments):
    result = ctypes.c_void_p()
    _call(pointer, index, *arguments, ctypes.byref(result))
    return result


def _sessions():
    """Audio sessions of this process on every active output; the caller releases each one."""
    found = []
    enumerator = ctypes.c_void_p()
    ctypes.oledll.ole32.CoCreateInstance(_guid(ENUMERATOR_CLASS), None, 1, _guid(ENUMERATOR), ctypes.byref(enumerator))
    devices = None
    try:
        devices = _get(enumerator, 3, ctypes.c_int(0), ctypes.c_uint(1))
        count = ctypes.c_uint()
        _call(devices, 3, ctypes.byref(count))
        for index in range(count.value):
            device = manager = sessions = None
            try:
                device = _get(devices, 4, ctypes.c_uint(index))
                manager = _get(device, 3, _guid(SESSION_MANAGER), ctypes.c_uint(1), ctypes.c_void_p())
                sessions = _get(manager, 5)
                total = ctypes.c_int()
                _call(sessions, 3, ctypes.byref(total))
                for position in range(total.value):
                    session = control = None
                    try:
                        session = _get(sessions, 4, ctypes.c_int(position))
                        control = _get(session, 0, _guid(SESSION_CONTROL))
                        process = ctypes.c_uint()
                        _call(control, 14, ctypes.byref(process))
                        if process.value == os.getpid():
                            found.append(control)
                            control = None
                    finally:
                        _release(control)
                        _release(session)
            except OSError:
                continue  # one unavailable output does not prevent naming the others
            finally:
                _release(sessions)
                _release(manager)
                _release(device)
    finally:
        _release(devices)
        _release(enumerator)
    return found


def name_sessions(name, icon):
    """Returns the number of sessions named."""
    initialized = ctypes.windll.ole32.CoInitializeEx(None, 0) >= 0
    try:
        sessions = _sessions()
        for session in sessions:
            try:
                _call(session, 5, ctypes.c_wchar_p(name), ctypes.c_void_p())
                _call(session, 7, ctypes.c_wchar_p(str(icon)), ctypes.c_void_p())
            finally:
                _release(session)
        return len(sessions)
    finally:
        if initialized:
            ctypes.windll.ole32.CoUninitialize()


def name_in_background(name, icon):
    """Never delays nor interrupts the voice: a failure only leaves the default name."""
    if sys.platform != 'win32':
        return

    def run():
        global _warned
        try:
            name_sessions(name, icon)
        except Exception as error:
            if not _warned:
                _warned = True
                logging.warning('Name in the Windows volume mixer not applied: %s', error)
    threading.Thread(target=run, daemon=True, name='Mio-AudioSession').start()
