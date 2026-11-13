"""Display the immutable package build, or the development revision."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent

def chat_title():
    try:
        info = json.loads((ROOT / 'PACKAGE-INFO.json').read_text(encoding='utf-8-sig'))
        build = info.get('build_id') or info['version']
        return 'Mio Chat App ' + str(build) + ' ' + str(info.get('command_language', ''))
    except (OSError, ValueError, KeyError, TypeError):
        info = json.loads((Path(__file__).with_name('build_info.json')).read_text(encoding='utf-8'))
        return 'Mio Chat App ' + info['revision']
