"""Find and open Mio Avatar, the separate desktop avatar application.

Mio Chat App works without the avatar. When the avatar is installed, Mio talks
to it through a small local "voice bridge" whose port the avatar writes in
``%APPDATA%/Mio Avatar/data/voice-bridge.json``.
"""
import json
import os
import socket
import subprocess
from pathlib import Path

from windows_processes import installed_program

AVATAR_NAME = 'Mio Avatar'


def avatar_running():
    """True when the avatar's voice bridge accepts connections."""
    data = Path(os.environ.get('APPDATA', '')) / AVATAR_NAME / 'data'
    try:
        port = int(json.loads((data / 'voice-bridge.json').read_text(encoding='utf-8'))['port'])
        with socket.create_connection(('127.0.0.1', port), timeout=0.3):
            return True
    except (OSError, ValueError, KeyError):
        return False


def ensure_avatar():
    """Make sure the avatar is open; return False when it is not installed (chat still works)."""
    if avatar_running():
        return True
    executable = installed_program(AVATAR_NAME, AVATAR_NAME + '.exe')
    if executable is None:
        return False
    subprocess.Popen([str(executable)], cwd=executable.parent, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return True
