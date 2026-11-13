"""Discover the installed Avatar Mio bridge, with prototype fallback; no polling."""
import os
from pathlib import Path

def avatar_data():
    local = Path(__file__).resolve().parent.parent / 'Avatar Mio' / 'data'
    roaming = os.environ.get('APPDATA')
    if roaming:
        installed = Path(roaming) / 'Mio Avatar' / 'data'
        if (installed / 'voice-bridge.json').is_file():
            return installed
    return local
