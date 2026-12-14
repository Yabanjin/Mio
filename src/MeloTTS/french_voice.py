"""French voices that can replace the one included with Mio.

A voice is one ``.miovoice`` file: a ZIP holding

* ``voice.json``: ``{"format": 1, "name": "...", "language": "French"}``;
* ``config.json``: the MeloTTS configuration of the model;
* ``model.pth``: the MeloTTS model.

Installing one copies it to ``MeloTTS/voices/<name>`` and chooses it in ``MeloTTS/config/voix_fr.json``, read by
``melo_server.py`` when the voice service starts. Without that file, the included voice speaks.
"""
import json
import re
import shutil
import tempfile
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VOICES = ROOT / 'voices'
CHOICE = ROOT / 'config/voix_fr.json'
INCLUDED = 'Siwis (included)'
MEMBERS = {'voice.json', 'config.json', 'model.pth'}
LARGEST = 1024 ** 3  # bytes once unpacked; a MeloTTS voice takes about 200 MB
WRONG_FILE = 'This is not a Mio voice file, or it is damaged. Download it again.'


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def check_config(config):
    """Refuse a model that cannot speak French in Mio."""
    try:
        valid = 'FR' in config['data']['spk2id'] and config['data']['sampling_rate'] == 44100 and config['symbols'] and config['model']
    except (KeyError, TypeError):
        valid = False
    if not valid:
        raise ValueError('This voice is not a French MeloTTS voice.')


def installed():
    """Voices of MeloTTS/voices: {name shown: folder name}."""
    found = {}
    for folder in sorted(VOICES.iterdir()) if VOICES.is_dir() else ():
        if (folder / 'config.json').is_file() and model_file(folder):
            try:
                name = read_json(folder / 'voice.json')['name']
            except (OSError, ValueError, KeyError):
                name = folder.name
            found[folder.name if name in found else name] = folder.name
    return found


def model_file(folder):
    """The model of a voice folder; G.pth is the name given by the MeloTTS training."""
    return next((path for path in (folder / 'model.pth', folder / 'G.pth') if path.is_file()), None)


def chosen():
    """Name of the voice in use."""
    try:
        folder = Path(read_json(CHOICE)['config_path']).parent.name
    except (OSError, ValueError, KeyError):
        return INCLUDED
    return next((name for name, place in installed().items() if place == folder), INCLUDED)


def choose(name):
    """Use this voice at the next start of the voice service."""
    if name == INCLUDED:
        CHOICE.unlink(missing_ok=True)
        return
    folder = VOICES / installed()[name]
    value = {'checkpoint_path': model_file(folder).relative_to(ROOT).as_posix(),
             'config_path': (folder / 'config.json').relative_to(ROOT).as_posix()}
    CHOICE.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')


def install(path):
    """Check a .miovoice file, copy it and choose it; return its name."""
    VOICES.mkdir(exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix='.installing-', dir=VOICES))
    try:
        try:
            with zipfile.ZipFile(path) as package:
                if set(package.namelist()) != MEMBERS or sum(item.file_size for item in package.infolist()) > LARGEST:
                    raise ValueError(WRONG_FILE)
                for member in MEMBERS:  # extraction also checks the checksum of each file
                    package.extract(member, staging)
            voice = read_json(staging / 'voice.json')
            config = read_json(staging / 'config.json')
            name = voice['name'].strip()
            supported = voice['format'] == 1 and voice['language'] == 'French'
        except (zipfile.BadZipFile, zlib.error, RuntimeError, EOFError, KeyError, TypeError, AttributeError, json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError(WRONG_FILE) from None
        place = re.sub(r'[^\w-]+', '-', name).strip('-')
        if not place or len(name) > 60 or name == INCLUDED:
            raise ValueError(WRONG_FILE)
        if not supported:
            raise ValueError('This voice needs a newer version of Mio.')
        check_config(config)
        folder = VOICES / place
        if folder.exists():  # same voice installed again, or its update
            shutil.rmtree(folder)
        staging.rename(folder)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    choose(name)
    return name
