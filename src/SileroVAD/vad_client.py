"""Small IPC client; Silero and ONNX Runtime live only in SileroVAD/env."""

import os
import json
import logging
import threading
import socket
import struct
import subprocess
import time

import numpy as np


VAD_DIR = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "SileroVAD"))
from service_python import service_python  # shared interpreter, or the one of the service
VAD_PYTHON = service_python(VAD_DIR)
VAD_SERVICE = os.path.join(VAD_DIR, "vad_service.py")


class VoiceActivityError(RuntimeError):
    pass


class VoiceActivityClient:
    def __init__(self):
        self.process = None
        self.connection = None
        self.lock = threading.RLock()
        self.failed = False
        from reglages_audio import number
        config = json.loads(open(os.path.join(VAD_DIR, "execution.json"), encoding="utf-8-sig").read())
        number(config, "ipc_timeout_seconds", 0, positive=True)
        number(config, "ipc_recovery_attempts", 0, integer=True)
        self.timeout = config["ipc_timeout_seconds"]
        self.recovery_attempts = config["ipc_recovery_attempts"]

    @staticmethod
    def _read_exact(connection, count):
        data = bytearray()
        while len(data) < count:
            part = connection.recv(count - len(data))
            if not part:
                raise VoiceActivityError("Silero VAD service disconnected")
            data.extend(part)
        return bytes(data)

    def start(self):
        if not os.path.isfile(VAD_PYTHON) or not os.path.isfile(VAD_SERVICE):
            raise VoiceActivityError("Silero VAD is not completely installed")
        self.process = subprocess.Popen(
            [VAD_PYTHON, "-u", VAD_SERVICE],
            cwd=VAD_DIR,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                raise VoiceActivityError("Silero VAD service stopped at startup")
            try:
                connection = socket.create_connection(("127.0.0.1", 9891), timeout=0.2)
                connection.settimeout(self.timeout)
                if self._read_exact(connection, 4) != b"VAD1":
                    connection.close()
                    raise VoiceActivityError("Invalid Silero VAD signature")
                self.connection = connection
                return
            except OSError:
                time.sleep(0.1)
        raise VoiceActivityError("Silero VAD service: no answer after ten seconds")

    def _exchange(self, request, reply_bytes, expected=None):
        with self.lock:
            if self.failed:
                raise VoiceActivityError('Silero VAD still unavailable after a retry; reload Mio.')
            last_error = None
            for attempt in range(self.recovery_attempts + 1):
                try:
                    if attempt:
                        logging.warning('Silero VAD: retry %s/%s after an IPC problem: %s', attempt, self.recovery_attempts, last_error)
                        self.close()
                        self.start()
                    if self.connection is None or self.process is None or self.process.poll() is not None:
                        raise VoiceActivityError('Silero VAD service not available')
                    self.connection.sendall(request)
                    reply = self._read_exact(self.connection, reply_bytes)
                    if expected is not None and reply != expected:
                        raise VoiceActivityError('Invalid Silero VAD reset answer')
                    return reply
                except (OSError, VoiceActivityError) as error:
                    last_error = error
                    # Never reuse a stream after a timeout or partially consumed reply.
                    if self.connection is not None:
                        self.connection.close()
                        self.connection = None
            self.failed = True
            raise VoiceActivityError('Silero VAD exchange impossible after a retry: '+str(last_error)) from last_error

    def reset(self):
        self._exchange(b'R', 1, expected=b'R')

    def probability(self, chunk):
        frame = np.ascontiguousarray(chunk.reshape(-1), dtype="<f4")
        if frame.size != 320:
            raise VoiceActivityError("Audio block not usable by Silero VAD")
        score = struct.unpack("<f", self._exchange(b"P" + frame.tobytes(), 4))[0]
        if not np.isfinite(score):
            raise VoiceActivityError("Invalid Silero VAD probability")
        return score

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=3)
        self.process = None
