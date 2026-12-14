"""Checks for the one-click distribution helpers; no service is started."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src' / 'MainApp'))
sys.path.insert(0, str(ROOT / 'src' / 'interface'))

import llm_auth
import service_python


class ServicePythonTests(unittest.TestCase):
    def test_own_environment_comes_first(self):
        with tempfile.TemporaryDirectory() as folder:
            own = Path(folder) / 'env' / 'Scripts' / 'python.exe'
            own.parent.mkdir(parents=True)
            own.write_text('')
            self.assertEqual(service_python.service_python(folder), str(own))

    def test_shared_interpreter_then_current_one(self):
        with tempfile.TemporaryDirectory() as folder:
            shared = Path(folder) / 'shared.exe'
            shared.write_text('')
            with patch.dict(os.environ, {'MIO_PYTHON': str(shared)}):
                self.assertEqual(service_python.service_python(Path(folder) / 'service'), str(shared))
            with patch.dict(os.environ, {'MIO_PYTHON': ''}):
                self.assertEqual(service_python.service_python(Path(folder) / 'service'), sys.executable)


class LlmAuthTests(unittest.TestCase):
    def test_header_only_when_a_key_is_saved(self):
        with patch('online_credentials.read_key', return_value='secret'):
            self.assertEqual(llm_auth.llm_headers('openai'), {'Authorization': 'Bearer secret'})
        with patch('online_credentials.read_key', return_value=''):
            self.assertEqual(llm_auth.llm_headers('openai'), {})
        with patch('online_credentials.read_key', side_effect=OSError):
            self.assertEqual(llm_auth.llm_headers('openai'), {})

    def test_each_connection_has_its_own_key(self):
        import online_credentials
        targets = {online_credentials.target(name) for name in ('mio', 'gpt', 'gemini')}
        self.assertEqual(len(targets), 3)
        with self.assertRaises(ValueError):
            online_credentials.target('other')


class RuntimePathTests(unittest.TestCase):
    def test_settings_paths_are_relative_to_the_installation(self):
        import runtime
        manager = runtime.Runtime.__new__(runtime.Runtime)
        self.assertEqual(manager.resolve('env/Scripts/python.exe'), runtime.INSTALL / 'env/Scripts/python.exe')
        absolute = Path(tempfile.gettempdir()).resolve()
        self.assertEqual(manager.resolve(str(absolute)), absolute)


if __name__ == '__main__':
    unittest.main()
