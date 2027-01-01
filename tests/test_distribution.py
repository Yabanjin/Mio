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


class SourceTests(unittest.TestCase):
    def test_every_name_used_is_defined(self):
        import builtins
        import symtable
        missing = []

        def visit(table, known, path):
            missing.extend((path.name, name.get_name()) for name in table.get_symbols()
                           if name.is_global() and name.is_referenced() and name.get_name() not in known)
            for child in table.get_children():
                visit(child, known, path)
        for path in (ROOT / 'src').rglob('*.py'):
            if {'third_party', 'hf_cache', 'env'} & set(path.parts):
                continue
            table = symtable.symtable(path.read_text(encoding='utf-8-sig'), str(path), 'exec')
            visit(table, {*dir(builtins), '__file__', *(name.get_name() for name in table.get_symbols())}, path)
        self.assertEqual(missing, [])


    def test_every_name_imported_exists(self):
        import ast
        trees = {}
        for path in (ROOT / 'src').rglob('*.py'):
            if not {'third_party', 'hf_cache', 'env'} & set(path.parts):
                trees[path] = ast.parse(path.read_text(encoding='utf-8-sig'))
        names = {}
        for path, tree in trees.items():
            defined = {node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.ClassDef))}
            defined |= {node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)}
            defined |= {(alias.asname or alias.name) for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
            names.setdefault(path.stem, set()).update(defined)
        missing = [(path.name, node.module, alias.name) for path, tree in trees.items() for node in ast.walk(tree)
                   if isinstance(node, ast.ImportFrom) and node.module in names for alias in node.names if alias.name not in names[node.module]]
        self.assertEqual(missing, [])


class RuntimePathTests(unittest.TestCase):
    def test_every_local_context_size_is_accepted(self):
        """A larger graphics card allows a larger context: the values proposed must never be refused."""
        import sys
        sys.path[:0] = [str(ROOT / 'src' / name) for name in ('MainApp', 'LM Studio', 'MemoireVectorielle')]
        import context_budget
        before = 0
        for size in range(17384, 40001, 197):
            values = context_budget.predefined_budgets(size)
            context_budget.check_budgets(size, values['history'], values['memory'])
            self.assertGreaterEqual(sum(values.values()), before)
            before = sum(values.values())
        self.assertEqual(context_budget.predefined_budgets(17384), {'history': 1678, 'memory': 1778})
        self.assertEqual(context_budget.predefined_budgets(32600), {'history': 10891, 'memory': 5445})

    def test_settings_paths_are_relative_to_the_installation(self):
        import runtime
        manager = runtime.Runtime.__new__(runtime.Runtime)
        self.assertEqual(manager.resolve('env/Scripts/python.exe'), runtime.INSTALL / 'env/Scripts/python.exe')
        absolute = Path(tempfile.gettempdir()).resolve()
        self.assertEqual(manager.resolve(str(absolute)), absolute)


if __name__ == '__main__':
    unittest.main()
