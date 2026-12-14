"""Installation of a French voice file, in a temporary folder; no model is loaded."""
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src' / 'MeloTTS'))
import french_voice

VOICE = {'format': 1, 'name': 'Test voice', 'language': 'French'}
CONFIG = {'data': {'spk2id': {'FR': 0}, 'sampling_rate': 44100}, 'symbols': ['a'], 'model': {'n_layers': 1}}


class FrenchVoiceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        (self.folder / 'config').mkdir()
        for name, value in {'ROOT': self.folder, 'VOICES': self.folder / 'voices', 'CHOICE': self.folder / 'config/voix_fr.json'}.items():
            patcher = patch.object(french_voice, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def voice_file(self, voice=VOICE, config=CONFIG, **others):
        path = self.folder / 'voice.miovoice'
        with zipfile.ZipFile(path, 'w') as package:
            package.writestr('voice.json', json.dumps(voice))
            package.writestr('config.json', json.dumps(config))
            package.writestr('model.pth', b'model')
            for name, data in others.items():
                package.writestr(name, data)
        return path

    def test_install_then_return_to_the_included_voice(self):
        self.assertEqual(french_voice.chosen(), french_voice.INCLUDED)
        self.assertEqual(french_voice.install(self.voice_file()), 'Test voice')
        self.assertEqual(french_voice.chosen(), 'Test voice')
        self.assertTrue((self.folder / json.loads(french_voice.CHOICE.read_text())['checkpoint_path']).is_file())
        french_voice.choose(french_voice.INCLUDED)
        self.assertEqual(french_voice.chosen(), french_voice.INCLUDED)
        self.assertEqual(french_voice.installed(), {'Test voice': 'Test-voice'})

    def test_wrong_files_change_nothing(self):
        damaged = self.folder / 'damaged.miovoice'
        damaged.write_bytes(b'not a package')
        files = [lambda: damaged, lambda: self.voice_file(extra='x'), lambda: self.voice_file(voice=dict(VOICE, format=2)),
                 lambda: self.voice_file(voice=dict(VOICE, name=' ')), lambda: self.voice_file(config={'data': {}})]
        for make in files:
            with self.assertRaises(ValueError):
                french_voice.install(make())
            self.assertEqual(list(french_voice.VOICES.iterdir()), [])
            self.assertFalse(french_voice.CHOICE.exists())


if __name__ == '__main__':
    unittest.main()
