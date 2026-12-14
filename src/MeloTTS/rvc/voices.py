"""Voices of the voice changer, one numbered slot each.

``voices/<slot>/voice.json`` holds ``{"name": "...", "pitch": 0}`` (pitch: semitones added to Mio's speech) and
``voices/<slot>/model.pth`` the RVC voice. The settings give each assistant a slot number.
No PyTorch here: the settings window uses this file too.
"""
import json
import shutil
from pathlib import Path

VOICES = Path(__file__).resolve().parent / 'voices'
MODELS = VOICES.parent / 'models'
PITCH_LIMIT = 24  # semitones, two octaves


def model(slot):
    return VOICES / str(slot) / 'model.pth'


def read(slot):
    """Name and pitch of a slot."""
    value = json.loads((VOICES / str(slot) / 'voice.json').read_text(encoding='utf-8-sig'))
    if not str(value.get('name', '')).strip() or type(value.get('pitch')) is not int or abs(value['pitch']) > PITCH_LIMIT:
        raise ValueError(f'Voice slot {slot}: name or pitch not valid.')
    return value


def installed():
    """{slot: {"name", "pitch"}}, in order."""
    found = {}
    for folder in VOICES.iterdir() if VOICES.is_dir() else ():
        if folder.name.isdigit() and model(folder.name).is_file():
            try:
                found[int(folder.name)] = read(folder.name)
            except (OSError, ValueError):
                found[int(folder.name)] = {'name': folder.name, 'pitch': 0}
    return dict(sorted(found.items()))


def write(slot, name, pitch):
    """Other fields stay, such as the credit of a voice supplied with Mio."""
    path = VOICES / str(slot) / 'voice.json'
    value = json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else {}
    value.update(name=name, pitch=pitch)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def free_slot():
    used = {int(folder.name) for folder in VOICES.iterdir() if folder.name.isdigit()} if VOICES.is_dir() else set()
    return next(number for number in range(len(used) + 1) if number not in used)


def add(checked_model, name):
    """Give the first free slot to a model already checked by import_voice.py; the pitch starts at 0."""
    slot = free_slot()
    folder = VOICES / str(slot)
    folder.mkdir(parents=True)
    shutil.move(str(checked_model), folder / 'model.pth')
    write(slot, name, 0)
    return slot


def remove(slot):
    shutil.rmtree(VOICES / str(slot))
