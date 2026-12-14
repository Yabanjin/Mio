"""Name and version of Mio shown in the window title (interface/build_info.json)."""
import json
from pathlib import Path


def chat_title():
    info = json.loads(Path(__file__).with_name('build_info.json').read_text(encoding='utf-8'))
    return f"Mio {info['channel']} {info['revision']}"
