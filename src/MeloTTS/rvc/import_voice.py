"""Check an RVC voice chosen by the user and add it to a free slot. Run by the settings window in the voice service's
Python:  python import_voice.py <voice.pth or .zip>

Prints one JSON line: {"slot": 5, "name": "..."} or {"error": "..."}.
"""
import json
import sys
import tempfile
import warnings
import zipfile
from pathlib import Path

warnings.filterwarnings('ignore')
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rvc import voices
from rvc.synthesizer import Voice

WRONG = 'This file is not an RVC voice, or it is damaged.'


def extract(path, folder):
    """The .pth itself, or the only one of a .zip (index files are not needed)."""
    if path.suffix.lower() != '.zip':
        return path
    with zipfile.ZipFile(path) as package:
        models = [item for item in package.infolist() if item.filename.lower().endswith('.pth')]
        if len(models) != 1:
            raise ValueError('This ZIP must hold exactly one .pth voice.')
        target = folder / Path(models[0].filename).name
        with package.open(models[0]) as source, target.open('wb') as output:
            while block := source.read(1 << 22):
                output.write(block)
    return target


def add(path):
    path = Path(path)
    if path.suffix.lower() == '.onnx':
        raise ValueError('ONNX voices cannot be imported: choose the .pth file of the voice.')
    with tempfile.TemporaryDirectory(dir=voices.VOICES) as folder:
        try:
            saved = torch.load(extract(path, Path(folder)), map_location='cpu', weights_only=True)  # data only, never code
            config, sings = saved['config'], saved.get('f0', 1)
            saved['weight']['enc_p.emb_phone.weight']
        except ValueError:
            raise
        except Exception as error:
            raise ValueError(WRONG) from error
        if not int(sings) or saved.get('vocoder', 'HiFi-GAN') != 'HiFi-GAN':
            raise ValueError('Only RVC voices with pitch (f0) are supported.')
        clean = {'config': config, 'weight': {name: value.half().clone() for name, value in saved['weight'].items()}}
        try:
            Voice(clean)
        except Exception as error:
            raise ValueError(WRONG) from error
        checked = Path(folder) / 'checked.pth'
        torch.save(clean, checked)
        return voices.add(checked, path.stem[:60])


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        number = add(sys.argv[1])
        print(json.dumps({'slot': number, 'name': voices.read(number)['name']}, ensure_ascii=False))
    except (OSError, ValueError, zipfile.BadZipFile) as problem:
        print(json.dumps({'error': WRONG if isinstance(problem, zipfile.BadZipFile) else str(problem)}, ensure_ascii=False))
        raise SystemExit(1)
