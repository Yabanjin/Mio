"""Best-effort, in-memory copy of final playback audio to the local Avatar Mio.

No output device changes, disk audio, microphone capture or network dependency
on the playback thread. The avatar consumes this copy silently for its lips.
"""
import http.client
import io
import json
import struct
import logging
import queue
import threading
import time
import uuid
import wave

import numpy as np
from avatar_discovery import avatar_data


class AvatarVoiceBridge:
    def __init__(self):
        self._queue = queue.Queue(maxsize=4)
        self._lock = threading.Lock()
        self._active = None
        self._thread = None

    @property
    def _discovery(self):
        return avatar_data() / 'voice-bridge.json'

    def start(self, data, rate, started_at, latency=0, motion=None, text=None, speaker=None, avatar_text=None):
        try:
            if not self._discovery.is_file():
                return None
            identifier = uuid.uuid4().hex
            with self._lock:
                self._active = identifier
                if self._thread is None:
                    self._thread = threading.Thread(target=self._run, name='avatar-voice-copy', daemon=True)
                    self._thread.start()
            if isinstance(text, str) and speaker == 'mio':
                self._put(('cue', identifier, None, 0, float(started_at), None, text, speaker))
            self._put(('audio', identifier, data, int(rate), float(started_at) + max(0, float(latency)), motion, text, speaker))
            return identifier
        except Exception:
            logging.debug('Avatar Mio: voice copy not available.', exc_info=True)
            return None

    def stop(self, identifier, completed=False, avatar_text=None, speaker=None):
        if not identifier:
            return
        try:
            with self._lock:
                if self._active == identifier:
                    self._active = None
            self._put(('stop', identifier, bool(completed), 0, 0, None, avatar_text, speaker))
        except Exception:
            logging.debug('Avatar Mio: stop notification unavailable.', exc_info=True)

    def _put(self, item):
        try:
            self._queue.put_nowait(item)
        except queue.Full:
            try:
                self._queue.get_nowait()
                self._queue.task_done()
            except queue.Empty:
                pass
            self._queue.put_nowait(item)

    def motion(self, event):
        """Best-effort local gesture when speech output is disabled."""
        try:
            if not self._discovery.is_file():
                return
            with self._lock:
                if self._thread is None:
                    self._thread = threading.Thread(target=self._run, name='avatar-voice-copy', daemon=True)
                    self._thread.start()
            self._put(('motion', uuid.uuid4().hex, None, 0, time.time(), event, None, None))
        except Exception:
            logging.debug('Avatar Mio: local motion unavailable.', exc_info=True)

    def _run(self):
        while True:
            kind, identifier, data, rate, started_at, motion, text, speaker = self._queue.get()
            connection = None
            try:
                target = json.loads(self._discovery.read_text(encoding='utf-8'))
                port, token = target.get('port'), target.get('token')
                if type(port) is not int or not 1 <= port <= 65535 or not isinstance(token, str) or len(token) != 64:
                    continue
                body = b''
                if kind == 'audio':
                    with self._lock:
                        if self._active != identifier:
                            continue
                    mono = data.mean(axis=1) if data.ndim > 1 else data
                    if rate <= 0 or len(mono) / rate > 120:
                        continue
                    pcm = (np.clip(mono, -1, 1) * 32767).astype('<i2').tobytes()
                    output = io.BytesIO()
                    with wave.open(output, 'wb') as writer:
                        writer.setnchannels(1)
                        writer.setsampwidth(2)
                        writer.setframerate(rate)
                        writer.writeframes(pcm)
                    body = output.getvalue()
                    with self._lock:
                        if self._active != identifier:
                            continue
                if kind == 'cue':
                    body = json.dumps({'text': text, 'speaker': speaker, 'avatarText': data if isinstance(data, str) else ''}, ensure_ascii=False).encode('utf-8')
                    if len(body) > 65536:
                        continue
                if kind == 'stop' and data is True and speaker == 'mio' and isinstance(text, str):
                    body = json.dumps({'completed': True, 'avatarText': text, 'speaker': speaker}, ensure_ascii=False).encode('utf-8')
                    if len(body) > 65536:
                        body = b''
                content_type = 'application/json' if kind == 'cue' or (kind == 'stop' and body) else 'audio/wav'
                if kind == 'audio' and isinstance(text, str) and speaker in ('mio', 'gpt', 'gemini'):
                    metadata = json.dumps({'text': text, 'speaker': speaker}, ensure_ascii=False).encode('utf-8')
                    if len(metadata) <= 65536:
                        body = struct.pack('<I', len(metadata)) + metadata + body
                        content_type = 'application/x-mio-speech'
                connection = http.client.HTTPConnection('127.0.0.1', port, timeout=.35)
                connection.request('POST', '/mio-voice', body=body, headers={
                    'Authorization': 'Bearer ' + token,
                    'Content-Type': content_type,
                    'X-Mio-Event': kind,
                    'X-Mio-Voice-Id': identifier,
                    'X-Mio-Started-Ms': str(started_at * 1000),
                    'X-Mio-Motion': motion or '',
                })
                connection.getresponse().read(256)
            except Exception:
                # Missing/closed avatar must never disrupt Mio or produce a chat error.
                logging.debug('Avatar Mio: local voice copy skipped.', exc_info=True)
            finally:
                if connection is not None:
                    connection.close()
                self._queue.task_done()


AVATAR_VOICE = AvatarVoiceBridge()
