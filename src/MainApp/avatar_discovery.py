"""Locate production Mio Avatar data in the Windows user profile; no polling."""
import os
from pathlib import Path

def avatar_data():
    roaming = Path(os.environ.get('APPDATA') or Path.home() / 'AppData' / 'Roaming')
    return roaming / 'Mio Avatar' / 'data'
