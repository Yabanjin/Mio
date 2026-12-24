"""Check the packages and files of an installation, without starting Mio, the microphone or a model.

Run by the installer; the result is also written to data/logs/installation-check.json.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'src'
MODULES = ('tkinter', 'numpy', 'scipy', 'torch', 'torchaudio', 'onnxruntime', 'faster_whisper', 'sounddevice', 'soundfile', 'vosk',
           'speechbrain', 'transformers', 'tokenizers', 'fastembed', 'pywebrtc_audio', 'lmstudio', 'langid', 'jwt', 'PIL', 'tkinterdnd2', 'melo.api')
MODELS = json.loads((ROOT / 'installer/models.json').read_text(encoding='utf-8'))
results = []


def record(name, ok, detail=''):
    results.append({'name': name, 'ok': bool(ok), 'detail': detail})
    print(('OK ' if ok else 'MISSING ') + name + (': ' + detail if detail else ''), flush=True)


def main():
    record('Python 3.11, 64 bits', sys.version_info[:2] == (3, 11) and sys.maxsize > 2 ** 32)
    environment = dict(os.environ, PYTHONUTF8='1', PYTHONPATH=str(ROOT / 'vendor/MeloTTS'), HF_HOME=str(SOURCE / 'MeloTTS/hf_cache'),
                       HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    for module in MODULES:  # one process each: a broken package does not hide the others
        done = subprocess.run([sys.executable, '-c', 'import ' + module], env=environment, capture_output=True, text=True,
                              encoding='utf-8', errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        record(module, done.returncode == 0, done.stderr[-800:] if done.returncode else '')
    # Only in this installation: the voice would otherwise take a missing file from this computer, or from the Internet.
    done = subprocess.run([sys.executable, '-c', "import nltk, sys; nltk.data.path[:] = [sys.prefix + '/nltk_data']; [nltk.data.find(name) for name in ('taggers/averaged_perceptron_tagger.zip', 'taggers/averaged_perceptron_tagger_eng/', 'corpora/cmudict.zip')]"],
                          env=environment, capture_output=True, text=True, encoding='utf-8', errors='replace',
                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    record('English pronunciation data', done.returncode == 0, done.stderr[-800:] if done.returncode else '')
    done = subprocess.run([sys.executable, '-c', 'import mio_main_app'], cwd=SOURCE / 'MainApp', env=environment, capture_output=True,
                          text=True, encoding='utf-8', errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    record("Mio's engine (settings and texts read)", done.returncode == 0, done.stderr[-800:] if done.returncode else '')
    for name in ('src/interface/mio_chat_interface.py', *MODELS):
        record(name, (ROOT / name).exists())
    folder = ROOT / 'data/logs'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'installation-check.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
    return 0 if all(item['ok'] for item in results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
