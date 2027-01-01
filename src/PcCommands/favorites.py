"""Favorites bar of Chrome and Firefox: read from their own files on this computer, never changed, never sent anywhere."""
import configparser
import json
import os
import sqlite3
from pathlib import Path
from urllib.parse import quote


def bar(firefox):
    """[(name, address)] in the order of the bar, folders included."""
    found = _firefox() if firefox else _chrome()
    return [(name, address) for name, address in found if address.startswith(('http://', 'https://'))]


def _chrome():
    data = Path(os.environ['LOCALAPPDATA']) / 'Google/Chrome/User Data'
    try:
        profile = json.loads((data / 'Local State').read_text(encoding='utf-8'))['profile'].get('last_used') or 'Default'
    except (OSError, ValueError, KeyError):
        profile = 'Default'
    found = []

    def visit(folder):
        for item in folder.get('children', []):
            if item.get('type') == 'url':
                found.append((item.get('name', ''), item.get('url', '')))
            else:
                visit(item)
    for name in ('AccountBookmarks', 'Bookmarks'):  # kept in the Google account, or on this computer only
        try:
            visit(json.loads((data / profile / name).read_text(encoding='utf-8'))['roots']['bookmark_bar'])
        except (OSError, ValueError, KeyError):
            continue
    return list(dict.fromkeys(found))


def _firefox():
    data = Path(os.environ['APPDATA']) / 'Mozilla/Firefox'
    profiles = configparser.ConfigParser()
    profiles.read(data / 'profiles.ini', encoding='utf-8')
    default = next((profiles[name]['default'] for name in profiles.sections() if name.startswith('Install') and 'default' in profiles[name]), '')
    file = (data / default / 'places.sqlite').resolve()
    if not default or not file.is_file():
        return []
    # Firefox keeps the file locked while it runs: read as it is on the disk.
    base = sqlite3.connect('file:' + quote(file.as_posix(), safe='/:') + '?mode=ro&immutable=1', uri=True)
    try:
        return base.execute("""with recursive inside(id) as (select id from moz_bookmarks where guid = 'toolbar_____'
            union all select b.id from moz_bookmarks b join inside on b.parent = inside.id)
            select coalesce(b.title, ''), p.url from moz_bookmarks b join inside on b.id = inside.id join moz_places p on p.id = b.fk
            where b.type = 1 order by b.parent, b.position""").fetchall()
    except sqlite3.Error:
        return []
    finally:
        base.close()
