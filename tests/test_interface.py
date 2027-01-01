"""Useful settings and Windows process-lifecycle checks; no Mio service startup."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import json
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src' / 'interface'))
import settings_store
from runtime import WindowsJob


class SettingsTests(unittest.TestCase):
    def test_invalid_values_rejected(self):
        for value in ({}, {'timeout': True}, {'timeout': '10'}):
            with self.assertRaises(ValueError):
                settings_store.validate(value, {'timeout': 10})

    def test_atomic_unicode_write(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(settings_store, 'ROOT', Path(folder)):
            path = Path(folder) / 'config.json'
            settings_store.write(path, {'message': 'Hello! ミオ'})
            self.assertEqual(settings_store.read(path), {'message': 'Hello! ミオ'})
            with self.assertRaises(ValueError):
                settings_store.write(path, {'invalid': float('nan')})
            self.assertEqual(settings_store.read(path), {'message': 'Hello! ミオ'})


class EngineTests(unittest.TestCase):
    def test_picture_notes_never_reach_the_reply(self):
        sys.path.insert(0, str(ROOT / 'src' / 'MainApp'))
        from chat_images import NoteFilter
        for opening, closing in (('<photo>', '</photo>'), ('<image 1>', '</image>'), ('[[photo]]', ''), ('[IMG: ', ']')):
            notes = NoteFilter(1)
            text = 'Nice! ' + opening + 'a red cat' + closing
            shown = ''.join(notes.feed(letter) for letter in text) + notes.flush()
            self.assertEqual((shown.strip(), notes.notes()), ('Nice!', ['a red cat']))
        # Both the streamed and the online replies go through the filter.
        self.assertEqual((ROOT / 'src/MainApp/mio_main_app.py').read_text(encoding='utf-8').count('note_filter.feed('), 2)

    def test_original_texts_follow_the_language_both_ways(self):
        import shutil
        import original_texts
        import settings_store
        source = settings_store.ROOT
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve()
            shutil.copytree(source / 'settings/defaults', root / 'settings/defaults')
            for path in (root / 'settings/defaults').rglob('*'):
                if path.is_file() and '.fr.' not in path.name:
                    used = root / path.relative_to(root / 'settings/defaults')
                    used.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, used)
            wake, stop = (root / f'MainApp/trigger/{name}/phrases.txt' for name in ('wake_up', 'couper_la_parole'))
            routing = root / 'settings/online/routing.json'
            stop.write_text('enough\n', encoding='utf-8')  # the user's own word
            calls = json.loads(routing.read_text(encoding='utf-8'))
            calls['gpt_wake_phrases'] = ['my robot']
            routing.write_text(json.dumps(calls), encoding='utf-8')
            english = wake.read_text(encoding='utf-8').split()
            with patch.object(settings_store, 'ROOT', root):
                self.assertGreater(len(original_texts.follow_language('en', 'fr')), 20)
                self.assertIn('tais la mio', wake.read_text(encoding='utf-8').splitlines())
                french = json.loads(routing.read_text(encoding='utf-8'))
                self.assertEqual((french['gpt_wake_phrases'], french['local_switch_phrases'][-1]), (['my robot'], 'tais la Mio'))
                original_texts.follow_language('fr', 'en')
            self.assertEqual(wake.read_text(encoding='utf-8').split(), english)
            self.assertEqual(json.loads(routing.read_text(encoding='utf-8')), calls)
            self.assertEqual(stop.read_text(encoding='utf-8'), 'enough\n')
            for path in (root / 'settings/defaults').rglob('*.fr.*'):  # everything else is English again
                place = path.with_name(path.name.replace('.fr.', '.')).relative_to(root / 'settings/defaults')
                if place.name not in ('pc_commands.json', 'routing.json') and 'couper_la_parole' not in place.parts:
                    self.assertEqual((root / place).read_text(encoding='utf-8').split(), (root / 'settings/defaults' / place).read_text(encoding='utf-8').split(), place)

    def test_personality_files_read_by_the_engine_exist(self):
        import re
        source = (ROOT / 'src/MainApp/mio_main_app.py').read_text(encoding='utf-8')
        for name in re.findall(r'prompt_dir, "(\w+\.txt)"', source):
            self.assertTrue((ROOT / 'src/MainApp/prompt' / name).is_file(), name)


class RuntimeTests(unittest.TestCase):

    @unittest.skipUnless(os.name == 'nt', 'Windows job lifecycle')
    def test_job_closes_child_tree(self):
        job = WindowsJob()
        child_code = 'import time; time.sleep(30)'
        code = 'import sys,subprocess,time; sys.stdin.readline(); p=subprocess.Popen([sys.executable,"-c",' + repr(child_code) + ']); print(p.pid,flush=True); time.sleep(30)'
        process = subprocess.Popen([sys.executable, '-c', code], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   text=True, creationflags=subprocess.CREATE_NO_WINDOW)
        child_handle = None
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        api.OpenProcess.restype = ctypes.c_void_p
        api.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        api.CloseHandle.argtypes = [ctypes.c_void_p]
        try:
            job.add(process)
            process.stdin.write('\n')
            process.stdin.flush()
            child_pid = int(process.stdout.readline())
            child_handle = api.OpenProcess(0x100000, False, child_pid)
            self.assertTrue(child_handle)
            job.close()
            process.wait(timeout=5)
            self.assertEqual(api.WaitForSingleObject(child_handle, 5000), 0)
        finally:
            job.close()
            if process.poll() is None:
                process.kill()
                process.wait()
            process.stdin.close()
            process.stdout.close()
            if child_handle:
                api.CloseHandle(child_handle)



class SessionTests(unittest.TestCase):
    """A whole start and stop with a small script in place of the services: nothing missing may block Mio."""

    def session(self, folder, port):
        import queue
        import runtime
        script = Path(folder) / 'service.py'
        script.write_text('import time; print("started", flush=True); time.sleep(60)', encoding='utf-8')
        manager = runtime.Runtime(queue.Queue())
        manager.config = {'python': sys.executable, 'startup_timeout_seconds': 30}
        manager.modules = dict.fromkeys(manager.modules, True)
        manager.connections['llm'] = {'engine': 'openai', 'model': ''}
        manager.connections['startup'] = {'use_custom_connections': False, 'programs': {
            'microphone_utility': {'launch_with_mio': True, 'executable': 'missing/program.exe', 'arguments': [], 'working_directory': ''}}}
        def unload_model(_):
            raise RuntimeError('engine lost')
        services = (('memory', str(script), 'vector_memory', port, 'MemoireVectorielle'),)
        return manager, (patch.object(runtime, 'LOGS', Path(folder) / 'logs'), patch.object(runtime, 'BUNDLED_SERVICES', services),
                         patch.object(runtime.Runtime, 'unload_model', unload_model),
                         patch('avatar_installation.ensure_avatar', return_value=False))

    def test_missing_parts_never_block_start_or_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            manager, patches = self.session(folder, 1)
            with patches[0], patches[1], patches[2], patches[3]:
                manager.start()
                kinds = []
                while not manager.events.empty():
                    kinds.append(manager.events.get()['kind'])
                self.assertEqual(kinds[-1], 'services_ready')
                service = manager.owned_programs[0]
                self.assertIsNone(service.poll())
                manager.stop()
                self.assertIsNotNone(service.poll())
                self.assertIn('engine lost', (Path(folder) / 'logs/shutdown.log').read_text(encoding='utf-8'))
                self.assertIn('microphone_utility', (Path(folder) / 'logs/interface-startup.log').read_text(encoding='utf-8'))

    def test_another_mio_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            manager, patches = self.session(folder, 1)
            with patches[0], patches[1], patches[2], patches[3], patch('runtime.health', return_value={'service': 'MemoireVectorielle'}):
                manager.start()
            events = []
            while not manager.events.empty():
                events.append(manager.events.get())
            self.assertEqual(events[-1]['kind'], 'startup_failed')
            self.assertIn('Another Mio session', events[-1]['text'])

if __name__ == '__main__':
    unittest.main()
