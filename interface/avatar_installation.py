"""Locate the separately installed Avatar through Windows registration."""
import json
import os
from pathlib import Path
import socket
import subprocess


def ensure_avatar():
    data=Path(os.environ.get('APPDATA',''))/'Mio Avatar/data'
    try:
        port=int(json.loads((data/'voice-bridge.json').read_text())['port'])
        with socket.create_connection(('127.0.0.1',port),timeout=.3): return True
    except (OSError,ValueError,KeyError): pass
    import winreg
    base=r'Software\Microsoft\Windows\CurrentVersion\Uninstall'
    for hive in (winreg.HKEY_CURRENT_USER,winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive,base) as registry:
                for i in range(winreg.QueryInfoKey(registry)[0]):
                    try:
                        with winreg.OpenKey(registry,winreg.EnumKey(registry,i)) as entry:
                            if winreg.QueryValueEx(entry,'DisplayName')[0]!='Mio Avatar': continue
                            try: exe=Path(winreg.QueryValueEx(entry,'InstallLocation')[0])/'Mio Avatar.exe'
                            except OSError: exe=Path(winreg.QueryValueEx(entry,'DisplayIcon')[0].split(',')[0].strip('"'))
                            if exe.is_file():
                                subprocess.Popen([str(exe)],cwd=exe.parent,creationflags=subprocess.CREATE_NO_WINDOW)
                                return True
                    except OSError: continue
        except OSError: continue
    return False
