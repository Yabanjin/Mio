"""Microphone and voice commands before Mio is started: « start » loads her, « shut down » closes everything. Nothing else.

Same microphone, same Vosk as Mio. The recognition of voices is loaded with her, so nobody can be told apart yet: the other commands
wait for her (Vosk gets MIO_COLD and does not listen for them). Nothing is recorded, written or sent anywhere.
The microphone is released when Mio's engine opens it, and taken again once she is stopped.
"""
import json
import logging
import os
import struct
import subprocess
import threading
from pathlib import Path

from settings_store import ROOT, read

VOSK = ROOT / 'VoskServer'
RATE, BLOCK, BLOCKS = 16000, 320, 5  # as Mio: 20 ms blocks, sent five by five
HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class ColdListener:
    def __init__(self, events, wanted):
        self.events, self.wanted = events, wanted  # queue of the window; tells whether voice commands are on
        self.lock = threading.Lock()
        self.session = None
        self.boost = None

    def start(self):
        with self.lock:
            if self.session is not None:
                return
            self.session = session = threading.Event()  # set = stop
        threading.Thread(target=self._run, args=(session,), daemon=True, name='Mio-Cold-Voice').start()

    def stop(self):
        with self.lock:
            session, self.session = self.session, None
        if session is not None:
            session.set()

    def close(self):
        """The window closes: MicroBoost goes too when it was opened here."""
        self.stop()
        if self.boost is not None and self.boost.poll() is None:
            self.boost.terminate()
        self.boost = None

    def _open_microboost(self):
        """Opened with the window, minimized, when the user has chosen to use it. Mio finds it running and keeps it."""
        config = read(ROOT / 'settings/components/startup.json')['programs']['microphone_utility']
        if config.get('launch_with_mio') is not True:
            return
        from windows_processes import MINIMIZED, running
        path = Path(os.path.expandvars(config['executable'].strip()))
        path = (path if path.is_absolute() else ROOT.parent / path).resolve()
        if path.suffix.casefold() != '.exe' or not path.is_file() or running(path):
            return
        window = subprocess.STARTUPINFO()
        window.dwFlags, window.wShowWindow = subprocess.STARTF_USESHOWWINDOW, MINIMIZED
        self.boost = subprocess.Popen([str(path), *config.get('arguments', [])], cwd=path.parent, startupinfo=window,
                                      stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _tell(self, kind, **values):
        self.events.put({'kind': kind, **values})

    def _run(self, session):
        process = microphone = None
        try:
            from module_settings import load_modules
            if not load_modules(ROOT)['voice_input']:
                return
            self._open_microboost()
            if not self.wanted():
                return
            import numpy as np
            import sounddevice as sd
            from microphone_input import MicrophoneInput
            from service_python import service_python
            from reglages_audio import resolve_input_device
            config = json.loads((ROOT / 'MainApp/config/peripheriques_audio.json').read_text(encoding='utf-8'))
            device = resolve_input_device(config, sd)
            process = subprocess.Popen([service_python(VOSK), '-u', str(VOSK / 'vosk_pipe_listener.py')], cwd=VOSK,
                                       env={**os.environ, 'MIO_COLD': '1'}, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                       stderr=subprocess.DEVNULL, creationflags=HIDDEN)
            threading.Thread(target=self._until_stopped, args=(session, process), daemon=True, name='Mio-Cold-Stop').start()
            waiting = []

            def heard(chunk, _at):
                waiting.append(chunk.copy())
                if len(waiting) >= BLOCKS:
                    pcm = (np.clip(np.concatenate(waiting, axis=0).reshape(-1), -1.0, 1.0) * 32767).astype('<i2').tobytes()
                    waiting.clear()
                    try:
                        process.stdin.write(struct.pack('<I', len(pcm)) + pcm)
                        process.stdin.flush()
                    except (OSError, ValueError):
                        pass  # Vosk is ending
            for line in process.stdout:
                if session.is_set():
                    break
                try:
                    event = json.loads(line.decode('utf-8', 'replace'))
                except ValueError:
                    continue
                if event.get('type') == 'ready':
                    microphone = MicrophoneInput(device, RATE, BLOCK, 2.0, heard, lambda error: self._tell('cold_failed', text=str(error)), preroll_seconds=0.1,
                                                 gate_rms_threshold=float(config['vb_cable_gate_rms']), gate_hold_seconds=float(config['vb_cable_gate_hold_ms']) / 1000)
                    microphone.start()
                    self._tell('cold_ready')
                elif event.get('type') == 'trigger' and event.get('kind') == 'pc':
                    self._tell('cold_command', command=event.get('command', ''))
        except Exception as error:  # never in the way of the window: the Start button still works
            logging.exception('Voice start unavailable')
            self._tell('cold_failed', text=str(error))
        finally:
            session.set()
            if microphone is not None:
                microphone.closed.set()
                microphone.thread.join(timeout=3)
            if process is not None:
                self._end(process)
            with self.lock:
                if self.session is session:
                    self.session = None

    @staticmethod
    def _end(process):
        try:
            process.stdin.close()  # Vosk ends by itself
            process.wait(timeout=3)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            process.kill()

    def _until_stopped(self, session, process):
        session.wait()
        self._end(process)
