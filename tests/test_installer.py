"""Installer checks on a small package in a temporary folder; nothing is installed and no window opens."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'installer'))
import build_package

SLOTS = 'src/MeloTTS/rvc/voices/'
PEOPLE = 'src/MainApp/config/contexte_reconnaissance.json'


def package(folder, files):
    archive = folder / 'package.zip'
    with zipfile.ZipFile(archive, 'w') as output:
        for name, text in files.items():
            output.writestr(name, text)
    return archive


@unittest.skipUnless(sys.platform == 'win32', 'Windows installer')
class InstallerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temporary.name)
        build_package.WORK = cls.folder
        cls.program = build_package.compile_program('checks.exe', '../tests/InstallerChecks.cs', 'EmbeddedPackage.cs', 'Installation.cs', 'VisualCpp.cs')

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def installer(self, name, files):
        """A copy of the checks program carrying this package, like Mio Setup.exe."""
        target = self.folder / (name + '.exe')
        shutil.copyfile(self.program, target)
        build_package.append_package(target, package(self.folder, files))
        return target

    def run_checks(self, program, *arguments):
        done = subprocess.run([str(program), *map(str, arguments)], capture_output=True, text=True, timeout=60,
                              creationflags=subprocess.CREATE_NO_WINDOW)
        return done.returncode, done.stdout

    def test_update_keeps_the_user_and_replaces_mio(self):
        target = self.folder / 'update'
        first = {'src/interface/build_info.json': '{"revision": "0.2"}', 'src/MainApp/old.py': '', 'src/MainApp/engine.py': 'one',
                 'src/interface/locales/fr.json': '{"a": "1"}', 'src/MainApp/prompt/Normal.txt': 'original',
                 PEOPLE: '{"aliases": {"user": "User", "child": "Child"}, "limits": {"a": 1}}'}
        self.assertEqual(self.run_checks(self.installer('first', first), 'extract', target, 'new'), (0, ''))
        (target / 'src/MainApp/prompt/Normal.txt').write_text('mine', encoding='utf-8')
        (target / PEOPLE).write_text('{"aliases": {"user": "Ana"}, "person_texts": {"Ana": "note"}, "limits": {"a": 5}}', encoding='utf-8')
        second = {name: text for name, text in first.items() if name != 'src/MainApp/old.py'}
        second.update({'src/MainApp/engine.py': 'two', 'src/interface/locales/fr.json': '{"a": "2"}', 'src/MainApp/prompt/Normal.txt': 'new',
                       PEOPLE: '{"aliases": {"user": "User", "child": "Child"}, "person_texts": {"User": "", "Child": ""}, "limits": {"a": 1, "b": 2}, "added": true}'})
        self.assertEqual(self.run_checks(self.installer('second', second), 'extract', target, 'update'), (0, ''))
        self.assertFalse((target / 'src/MainApp/old.py').exists())
        self.assertEqual((target / 'src/MainApp/engine.py').read_text(), 'two')
        self.assertEqual(json.loads((target / 'src/interface/locales/fr.json').read_text()), {'a': '2'})
        self.assertEqual((target / 'src/MainApp/prompt/Normal.txt').read_text(), 'mine')
        self.assertEqual(json.loads((target / PEOPLE).read_text()), {'aliases': {'user': 'Ana'}, 'person_texts': {'Ana': 'note'}, 'limits': {'a': 5, 'b': 2}, 'added': True})

    def test_update_takes_the_new_token_ceilings(self):
        target, name = self.folder / 'ceilings', 'src/MainApp/config/context_allocations.json'
        self.assertEqual(self.run_checks(self.installer('ceilings-1', {name: '{"local": {"message": 1024}, "online": {"history_tokens": {"gpt": 500}}}'}),
                                         'extract', target, 'new'), (0, ''))
        (target / name).write_text('{"local": {"message": 1024}, "online": {"history_tokens": {"gpt": 900}}}', encoding='utf-8')
        self.assertEqual(self.run_checks(self.installer('ceilings-2', {name: '{"local": {"message": 1624}, "online": {"history_tokens": {"gpt": 500}}}'}),
                                         'extract', target, 'update'), (0, ''))
        self.assertEqual(json.loads((target / name).read_text()), {'local': {'message': 1624}, 'online': {'history_tokens': {'gpt': 900}}})

    def test_update_replaces_only_the_values_never_changed(self):
        target, config, words = self.folder / 'originals', 'src/MainApp/config/fonctionnement.json', 'src/MainApp/trigger/sleep/phrases.txt'
        def files(threshold, words_en, words_fr):
            text = json.dumps({'threshold': threshold, 'silence': threshold, 'list': [threshold], 'group': {'a': threshold, 'b': threshold}})
            return {config: text, 'src/settings/defaults/' + config[4:]: text, words: words_en,
                    'src/settings/defaults/' + words[4:]: words_en, 'src/settings/defaults/' + words[4:-4] + '.fr.txt': words_fr}
        self.assertEqual(self.run_checks(self.installer('originals-1', files(0.4, 'rest', 'dors')), 'extract', target, 'new'), (0, ''))
        (target / config).write_text(json.dumps({'threshold': 0.4, 'silence': 0.7, 'list': [0.4], 'group': {'a': 0.9, 'b': 0.4}}), encoding='utf-8')
        (target / words).write_text('dors\r\n', encoding='utf-8')  # the user took the French original
        second = self.installer('originals-2', files(0.3, 'sleep', 'dort'))
        self.assertEqual(self.run_checks(second, 'extract', target, 'update'), (0, ''))
        self.assertEqual(json.loads((target / config).read_text()), {'threshold': 0.3, 'silence': 0.7, 'list': [0.3], 'group': {'a': 0.9, 'b': 0.3}})
        self.assertEqual((target / words).read_text(), 'dort')
        (target / words).write_text('my own word', encoding='utf-8')
        self.assertEqual(self.run_checks(second, 'extract', target, 'update'), (0, ''))
        self.assertEqual((target / words).read_text(), 'my own word')

    def test_update_keeps_renamed_personality_texts(self):
        target, folder = self.folder / 'former', 'src/MainApp/prompt/'
        program = self.installer('former-setup', {folder + name: 'original' for name in ('Common.txt', 'Child.txt', 'Adult.txt', 'Normal.txt')})
        (target / folder).mkdir(parents=True)
        for name, text in (('src/MainApp/config/conditions_prompt.json', '{"woman_mode": {"display_name": "Mamie"}}'),
                           ('src/settings/components/identity.json', '{"primary_profile_key": "Ana"}')):
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            (target / name).write_text(text, encoding='utf-8')
        for name in ('Commun.txt', 'Mamie.txt', 'Ana.txt'):  # a former name, and two names chosen by the user
            (target / folder / name).write_text('mine', encoding='utf-8')
        self.assertEqual(self.run_checks(program, 'extract', target, 'update'), (0, ''))
        self.assertEqual(sorted(path.name for path in (target / folder).iterdir()), ['Ana.txt', 'Child.txt', 'Commun.txt', 'Mamie.txt'])
        self.assertEqual((target / folder / 'Mamie.txt').read_text(), 'mine')

    def test_update_keeps_the_voices_of_the_user(self):
        target = self.folder / 'voices'
        files = {SLOTS + '0/voice.json': '{"pitch": 4}', SLOTS + '0/model.pth': 'ours', SLOTS + '1/model.pth': 'ours'}
        program = self.installer('voices-setup', files)
        self.assertEqual(self.run_checks(program, 'extract', target, 'new'), (0, ''))
        shutil.rmtree(target / SLOTS / '1')
        (target / SLOTS / '0/model.pth').write_text('mine')
        self.assertEqual(self.run_checks(program, 'extract', target, 'update'), (0, ''))
        self.assertFalse((target / SLOTS / '1').exists())
        self.assertEqual((target / SLOTS / '0/model.pth').read_text(), 'mine')

    def test_damaged_package_is_refused(self):
        program = self.installer('damaged', {'src/a.txt': 'x' * 500})
        data = bytearray(program.read_bytes())
        data[self.program.stat().st_size + 40] ^= 1
        program.write_bytes(data)
        code, message = self.run_checks(program, 'extract', self.folder / 'nothing', 'new')
        self.assertEqual(code, 1)
        self.assertIn('damaged', message)
        self.assertFalse((self.folder / 'nothing').exists())

    def test_package_in_a_separate_file(self):
        program = self.folder / 'large.exe'
        shutil.copyfile(self.program, program)
        self.assertIn('package is missing', self.run_checks(program, 'version')[1])
        build_package.append_package(program.with_suffix('.package'), package(self.folder, {'src/interface/build_info.json': '{"revision": "9.9"}'}))
        self.assertEqual(self.run_checks(program, 'version'), (0, '9.9'))

    def test_files_outside_the_folder_are_refused(self):
        code, _ = self.run_checks(self.installer('outside', {'../outside.txt': 'x'}), 'extract', self.folder / 'inside', 'new')
        self.assertEqual(code, 1)
        self.assertFalse((self.folder / 'outside.txt').exists())

    def test_missing_or_old_microsoft_libraries_are_detected(self):
        folder = self.folder / 'system'
        folder.mkdir()
        self.assertEqual(self.run_checks(self.program, 'libraries', folder), (0, 'missing'))
        for name in ('msvcp140.dll', 'vcruntime140.dll', 'vcruntime140_1.dll'):
            shutil.copyfile(self.program, folder / name)  # a file without a version: too old
        self.assertEqual(self.run_checks(self.program, 'libraries', folder), (0, 'missing'))

    def test_a_new_computer_receives_everything(self):
        """Nothing is left to download, or to find missing, when Mio is started for the first time."""
        environment = (ROOT / 'installer/PythonEnvironment.cs').read_text(encoding='utf-8')
        for name in ('averaged_perceptron_tagger ', 'averaged_perceptron_tagger_eng', 'cmudict'):
            self.assertIn(name, environment)
        self.assertIn("sys.prefix + '/nltk_data'", (ROOT / 'scripts/check_installation.py').read_text(encoding='utf-8'))
        self.assertIn('installer/redist/VC_redist.x64.exe', json.loads((ROOT / 'installer/models.json').read_text(encoding='utf-8')))

    def test_running_installation_is_detected(self):
        root = self.folder / 'running'
        root.mkdir()
        code, text = self.run_checks(self.program, 'save', root)
        self.assertEqual(code, 0)
        self.assertRegex(text, r'^0\.2 one\.lnk Mio-[0-9a-f]{16}$')
        self.assertEqual(self.run_checks(self.program, 'stopped', root)[0], 0)
        inside = root / 'service.exe'
        shutil.copyfile(self.program, inside)
        process = subprocess.Popen([str(inside), 'wait'], stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            process.stdout.read(5)
            code, message = self.run_checks(self.program, 'stopped', root)
            self.assertEqual(code, 1)
            self.assertIn('service.exe', message)
        finally:
            process.kill()
            process.wait()
            process.stdout.close()


if __name__ == '__main__':
    unittest.main()
