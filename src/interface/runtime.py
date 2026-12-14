"""Start, watch and stop one Mio session (one-click installation).

Overview
--------
The interface window (``mio_chat_interface.py``) creates one :class:`Runtime`
and calls :meth:`Runtime.start` in a background thread. Startup runs in this
order, and each step can be cancelled with the Stop button:

1. checks: interpreter present, timeout valid, no other Mio running;
2. the bundled services: transcription, voice (with its voice changer) and
   memory, started and left to load;
3. programs enabled with "Launch with Mio" (MicroBoost, camera controller...);
4. the LLM engine (LM Studio or any configured server) through
   ``MainApp/local_engine.py``;
5. the window starts ``MainApp/mio_main_app.py`` and hands the process over
   with :meth:`adopt`.

Nothing in steps 2 to 4 prevents Mio from starting: MainApp waits for its
modules itself, goes on without the missing ones and says it in the chat
(``MainApp/module_health.py``).

Every process started here belongs to a :class:`~windows_job.WindowsJob`, so
Windows ends them all if the interface exits, even after a crash. Only LM
Studio is left out: it stays open during a reload.

With "Use custom connections" enabled (Settings), step 2 is skipped: Mio then
uses services the user runs elsewhere and only launches the programs
explicitly configured.

Paths
-----
``ROOT`` is the application folder (``src``). Paths written in
``settings/interface.json`` (interpreter, models) are relative to the
installation folder, one level above (``INSTALL``).

Events sent to the window (``self.events``): ``loading`` (progress text),
``services_ready``, ``startup_failed``, ``stopped``, ``stop_failed``.
"""
import ctypes
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from component_connections import load_connections
from module_settings import load_modules, needs_component
from service_checks import endpoint_available, health, listening
from settings_store import APPLICATION, ROOT, read
from windows_job import WindowsJob
from windows_processes import end_script

HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
INSTALL = ROOT.parent
LOGS = ROOT / 'logs'

# Bundled services launched by Mio: (name, script relative to ROOT, component, port, "service" of its /health page).
BUNDLED_SERVICES = (
    ('transcription', 'Whisper Turbo/whisper_turbo_server.py', 'transcription', 9000, 'WhisperTurbo'),
    ('voice', 'MeloTTS/melo_server.py', 'french_voice', 9882, 'MeloTTS'),
    ('memory', 'MemoireVectorielle/vector_memory_server.py', 'vector_memory', 9893, 'MemoireVectorielle'),
)


def service_settings():
    """Settings read once by long-lived services; a change requires a restart.

    The window compares this snapshot with the files to know whether
    Save + Reload must restart the services. Nothing is started or probed.
    """
    groups = ('Whisper Turbo', 'MemoireVectorielle', 'MemoryReranker', 'Speechbrain', 'SileroVAD', 'VoskServer',
              'WebRTC', 'MeloTTS/config')
    names = {'config.json', 'execution.json', 'profiles.json', 'seuils.json', 'vitesse.json', 'voix_fr.json'}
    result = {}
    for group in groups:
        for path in sorted((ROOT / group).glob('*.json')):
            if path.name in names:
                result[str(path.relative_to(ROOT))] = read(path)
    return result


class Runtime:
    """One Mio session: the services it started and how to stop them."""

    def __init__(self, events):
        self.events = events
        self.cancel = threading.Event()      # set by Stop: every wait loop checks it
        self.closing = False                 # True when the window closes: Mio shuts down for good
        self.finished = threading.Event()    # set when start() has returned
        self.stop_lock = threading.Lock()
        self.config = read(APPLICATION)
        self.modules = load_modules(ROOT)
        self.service_config = service_settings()
        self.connections = load_connections()
        self.custom = self.connections['startup']['use_custom_connections']
        self.job = None                      # WindowsJob created by start()
        self.process = None                  # MainApp, handed over by adopt()
        self.loader = None                   # program that prepares the LLM engine
        self.owned_programs = []             # services and programs started here
        self.program_logs = []               # open log files of those programs
        self.retained_handles = []           # services started by MainApp itself

    # ----- small helpers ---------------------------------------------------

    def resolve(self, value):
        """Absolute path for a setting: environment variables expanded, relative to INSTALL."""
        path = Path(os.path.expandvars(os.path.expanduser(str(value))))
        return path if path.is_absolute() else INSTALL / path

    def python(self):
        return str(self.resolve(self.config['python']))

    def environment(self):
        """Environment shared by Mio's Python processes."""
        env = dict(os.environ, MIO_BACKGROUND_START='1', PYTHONUTF8='1', PYTHONIOENCODING='utf-8',
                   MIO_PYTHON=self.python(), HF_HOME=str(ROOT / 'huggingface'),
                   HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
        vendor = INSTALL / 'vendor' / 'MeloTTS'
        env['PYTHONPATH'] = os.pathsep.join(filter(None, (str(ROOT), str(vendor), env.get('PYTHONPATH', ''))))
        return env

    def message(self, text):
        """Show progress in the window and keep it in logs/interface-startup.log."""
        LOGS.mkdir(parents=True, exist_ok=True)
        with (LOGS / 'interface-startup.log').open('a', encoding='utf-8') as output:
            output.write(time.strftime('%Y-%m-%d %H:%M:%S ') + text + '\n')
        self.events.put({'kind': 'loading', 'text': text})

    def check_cancel(self):
        if self.cancel.is_set():
            raise InterruptedError('Startup cancelled')

    def spawn(self, name, arguments, cwd, env=None, attached=True):
        """Start a process without a console; its output goes to logs/<name>.log. Attached: it ends with the session."""
        self.check_cancel()
        LOGS.mkdir(parents=True, exist_ok=True)
        log = (LOGS / (re.sub(r'[^\w.-]', '_', name) + '.log')).open('w', encoding='utf-8')  # this start only
        self.program_logs.append(log)
        process = subprocess.Popen(arguments, cwd=cwd, env=env or self.environment(), stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, creationflags=HIDDEN)
        if attached:
            self.owned_programs.append(process)
            if self.job:
                self.job.add(process)
        return process

    # ----- startup ---------------------------------------------------------

    def preflight(self):
        """Refuse to start when something would make the session fail halfway."""
        if not Path(self.python()).is_file():
            raise FileNotFoundError(f'Python not found: {self.python()}. Reinstall Mio.')
        timeout = self.config['startup_timeout_seconds']
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 30 <= timeout <= 1800:
            raise ValueError('Startup timeout must be between 30 and 1800 seconds.')
        # One window per installation: an engine still running is what an interrupted shutdown left behind.
        end_script(ROOT / 'MainApp/mio_main_app.py')
        if not self.custom:
            for name, _, component, port, signature in BUNDLED_SERVICES:
                if needs_component(self.modules, component):
                    running = health(f'http://127.0.0.1:{port}/health')
                    if isinstance(running, dict) and running.get('service') == signature:
                        raise RuntimeError('Another Mio session is running. Close it first.')  # memories must not mix

    def start_bundled_services(self):
        """Started here, loaded on their own: MainApp waits for them."""
        for name, script, component, port, _ in BUNDLED_SERVICES:
            if needs_component(self.modules, component):
                if listening(port):
                    self.message(f'{name}: port {port} is already in use by another program.')
                    continue
                path = ROOT / script
                self.spawn(name, [self.python(), '-u', str(path)], str(path.parent))

    def start_programs(self):
        """Programs enabled with "Launch with Mio"; one that cannot start is written in the log and the next one follows."""
        for name, program in self.connections['startup']['programs'].items():
            if name == 'llm' or not program.get('launch_with_mio') or not needs_component(self.modules, name):
                continue
            if endpoint_available(self.connections.get(name, {}).get('health_url', '')):
                self.message(f'{name}: using the available service')
                continue
            try:
                executable = self.resolve(program['executable'].strip())
                folder = program['working_directory'].strip()
                self.spawn(name, [str(executable), *program['arguments']],
                           str(self.resolve(folder) if folder else executable.parent), env=dict(os.environ))
            except (OSError, ValueError, TypeError) as error:
                self.message(f'{name}: not started ({error}). Check Settings.')

    def start_llm(self):
        """LM Studio and its model, or the address of another engine. Without it, the chat says what to do."""
        if not self.modules['local_llm_enabled']:
            return
        self.message('Loading the language model…')
        self.loader = self.spawn('llm-load', [self.python(), '-u', str(ROOT / 'MainApp/local_engine.py')], str(ROOT),
                                 attached=False)
        deadline = time.monotonic() + float(self.config['startup_timeout_seconds'])
        while self.loader.poll() is None and time.monotonic() < deadline:
            self.check_cancel()
            self.cancel.wait(0.5)
        if self.loader.poll() is None:
            self.loader.terminate()
        if self.loader.wait():
            self.message('Mio’s model is not available: she starts without it and says so in the chat.')

    def start(self):
        """Background thread: bring every needed service up, then send ``services_ready``."""
        try:
            (LOGS / 'interface-startup.log').unlink(missing_ok=True)
            self.preflight()
            from avatar_installation import ensure_avatar
            if not ensure_avatar():
                self.message('Mio Avatar is not installed: the chat works without it.')
            self.job = WindowsJob()
            if not self.custom:
                self.start_bundled_services()
            self.start_programs()
            self.start_llm()
            self.check_cancel()
            self.events.put({'kind': 'services_ready'})
        except Exception as error:
            cancelled = isinstance(error, InterruptedError) or self.cancel.is_set()
            if not cancelled:
                self.message('Startup failed: ' + str(error))
            try:
                self.stop()
            except Exception as stop_error:
                self.events.put({'kind': 'stop_failed', 'text': f'{error}\n{stop_error}'})
                return
            self.events.put({'kind': 'stopped' if cancelled else 'startup_failed', 'text': '' if cancelled else str(error)})
        finally:
            self.finished.set()

    def adopt(self, process):
        """The window started MainApp: it now belongs to the session (stopped with it)."""
        self.process = process
        if self.job:
            self.job.add(process)

    def retain_service(self, pid):
        """MainApp reports a service it started itself, so Stop can end it too."""
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        api.OpenProcess.restype = ctypes.c_void_p
        handle = api.OpenProcess(0x100001, False, int(pid))  # SYNCHRONIZE | PROCESS_TERMINATE
        if handle:
            self.retained_handles.append(handle)

    # ----- stop --------------------------------------------------------------

    def stop_retained_services(self):
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
        api.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        api.CloseHandle.argtypes = [ctypes.c_void_p]
        for handle in self.retained_handles:
            api.TerminateProcess(handle, 0)
            api.WaitForSingleObject(handle, 5000)
            api.CloseHandle(handle)
        self.retained_handles.clear()

    def close_lm_studio(self):
        """LM Studio opens with Mio and closes with her. It stays open after a problem or during a reload, so that a
        model can be chosen in it; it also closes when Mio was given another engine."""
        if not self.modules['local_llm_enabled'] or self.connections['llm'].get('engine', 'lmstudio') != 'lmstudio':
            return
        if not self.closing and load_connections()['llm'].get('engine', 'lmstudio') == 'lmstudio':
            return
        for name in ('LM Studio.exe', 'llmster.exe'):
            subprocess.run(['taskkill', '/IM', name, '/T', '/F'], creationflags=HIDDEN, capture_output=True, timeout=20)

    def stop_engine(self):
        """Mio's engine first: while it runs, it takes a stopped service for a breakdown and starts it again."""
        if self.process is None or self.process.poll() is not None:
            return
        try:
            self.process.stdin.close()  # asks it to finish
            self.process.wait(timeout=10)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            subprocess.run(['taskkill', '/PID', str(self.process.pid), '/T', '/F'], creationflags=HIDDEN,
                           capture_output=True, timeout=20)

    def stop_loader(self):
        if self.loader is not None and self.loader.poll() is None:
            self.loader.terminate()

    def unload_model(self):
        if self.modules['local_llm_enabled']:
            subprocess.run([self.python(), str(ROOT / 'MainApp/local_engine.py'), 'stop'], cwd=ROOT, env=self.environment(),
                           creationflags=HIDDEN, capture_output=True, timeout=60, check=True)

    def stop_programs(self):
        for process in reversed(self.owned_programs):
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
        self.owned_programs.clear()
        if self.job:
            self.job.close()  # Windows ends anything still attached
            self.job = None
        for log in self.program_logs:
            log.close()
        self.program_logs.clear()

    def stop(self):
        """Closing or reloading is never refused: a step that fails is written in logs/shutdown.log and the next one
        follows. Safe to call more than once."""
        with self.stop_lock:
            self.cancel.set()
            for step in (self.stop_engine, self.stop_loader, self.unload_model, self.close_lm_studio,
                         self.stop_retained_services, self.stop_programs):
                try:
                    step()
                except Exception as error:
                    detail = getattr(error, 'stderr', None) or b''
                    LOGS.mkdir(parents=True, exist_ok=True)
                    with (LOGS / 'shutdown.log').open('a', encoding='utf-8') as output:
                        output.write(f'\n{step.__name__}: {error}\n' + detail.decode('utf-8', errors='replace'))
