"""One microphone stream, shared by continuous Vosk and utterance capture."""

import logging
import queue
import threading
import time
from collections import deque

import sounddevice as sd
import numpy as np

from reglages_audio import ChannelMixer, input_channels


class MicrophoneInput:
    def __init__(self, device, sample_rate, block_samples, queue_seconds, on_chunk, on_error,
                 preroll_seconds=2.0, process_chunk=None,
                 gate_rms_threshold=0.0, gate_hold_seconds=0.0,
                 whisper_gate_rms_threshold=0.003, capture_state=None):
        self.device = device
        self.sample_rate = sample_rate
        self.block_samples = block_samples
        self.on_chunk = on_chunk
        self.on_error = on_error
        self.capture_state = capture_state
        self.process_chunk = process_chunk
        self.gate_rms_threshold = gate_rms_threshold
        self.gate_hold_seconds = gate_hold_seconds
        self.gate_open_until = 0.0
        self.whisper_gate_rms_threshold = whisper_gate_rms_threshold
        self.whisper_gate_open_until = 0.0
        self.dropped_frames = 0
        self.frames = queue.Queue(maxsize=max(1, int(queue_seconds * sample_rate / block_samples)))
        # Both pipeline stages share the original queue capacity; no extra audio budget.
        self.raw_frames = queue.Queue(maxsize=self.frames.maxsize)
        self._slots = threading.BoundedSemaphore(self.frames.maxsize)
        self._revision = 0
        self._processing_error = None
        self._logged_drops = 0
        self.history = deque(maxlen=max(1, int((preroll_seconds + queue_seconds) * sample_rate / block_samples)))
        self.whisper_onset_levels = deque(maxlen=self.history.maxlen)
        self.history_lock = threading.Lock()
        self.preroll_seconds = preroll_seconds
        self.ready = threading.Event()
        self.closed = threading.Event()
        self.error = ""
        self.mixer = ChannelMixer(sample_rate)  # kept when the stream reopens
        self.audio_stats_started = time.monotonic()
        self.audio_stats = np.zeros((3, 4), dtype=np.float64)
        self.audio_stats_frames = 0
        self.audio_stats_eligible = 0

    def _log_audio_levels(self, raw, gated, cleaned, eligible):
        for row, audio in zip(self.audio_stats, (raw, gated, cleaned)):
            row[0] += float(np.sum(audio * audio))
            row[1] = max(row[1], float(np.max(np.abs(audio))))
            row[2] += int(np.count_nonzero(np.abs(audio) >= 0.999))
            row[3] += audio.size
        self.audio_stats_frames += 1
        self.audio_stats_eligible += int(eligible)
        if time.monotonic() - self.audio_stats_started < 5.0:
            return
        labels = []
        for name, row in zip(("VB Cable", "after Whisper gate", "after WebRTC Whisper"), self.audio_stats):
            labels.append("%s RMS %.2f%% / peak %.2f%% / clipped %.2f%%" % (
                name, 100 * np.sqrt(row[0] / row[3]), 100 * row[1], 100 * row[2] / row[3]))
        logging.info("Audio diagnostic: %s; accepted capture blocks %s/%s.",
                     " ; ".join(labels), self.audio_stats_eligible, self.audio_stats_frames)
        self.audio_stats.fill(0)
        self.audio_stats_frames = self.audio_stats_eligible = 0
        self.audio_stats_started = time.monotonic()

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True, name="Mio-Microphone")
        self.thread.start()

    def _drain(self, fifo):
        while True:
            try:
                fifo.get_nowait()
            except queue.Empty:
                return
            self._slots.release()

    def clear(self, after=None, generation=None):
        """Forget the sound; with after, only what came before that moment: the rest now belongs to this generation."""
        with self.history_lock:
            if after is not None:
                kept = [(stamp, chunk, generation) for stamp, chunk, _ in self.history if stamp > after]
                self.history.clear()
                self.history.extend(kept)
                self._drain(self.frames)
                return
            self._revision += 1
            self.history.clear()
            self.whisper_onset_levels.clear()
            self._drain(self.frames)
            self._drain(self.raw_frames)

    def _offer_capture(self, packet):
        if not self._slots.acquire(blocking=False):
            # Processed frames are older than raw frames. Never block the reader.
            removed = False
            for fifo in (self.frames, self.raw_frames):
                try:
                    fifo.get_nowait()
                except queue.Empty:
                    continue
                self._slots.release()
                removed = True
                break
            self.dropped_frames += 1
            if not removed or not self._slots.acquire(blocking=False):
                return
        try:
            self.raw_frames.put_nowait(packet)
        except queue.Full:
            self._slots.release()
            self.dropped_frames += 1

    def whisper_start_allowed(self, captured_at):
        # Threshold is evaluated on the same pre-WebRTC sample as the GUI gate.
        # Gate hold may preserve a word ending, but cannot open a new phrase.
        with self.history_lock:
            return next((allowed for stamp, allowed in reversed(self.whisper_onset_levels)
                         if stamp == captured_at), False)

    def read(self, timeout=0.1):
        frame = self.frames.get(timeout=timeout)
        self._slots.release()
        return frame

    def before(self, detected_at, generation, not_before, *, playback_start=None, playback_end=None, used_until=0.0):
        """Return contiguous eligible history before this detection, oldest first."""
        lower = max(not_before, detected_at - self.preroll_seconds)
        with self.history_lock:
            # Enable overlap only while the end of playback is still in retained history.
            # History holds the cleaned Whisper branch, never raw/Vosk microphone audio.
            recover = (playback_start is not None and playback_end is not None
                       and playback_start < playback_end
                       and any(playback_start <= stamp <= playback_end for stamp, _, _ in self.history)
                       and detected_at - playback_end <= self.preroll_seconds)
            if recover:
                lower = playback_start
            lower = max(lower, used_until)  # sound of a command already done
            preceding = []
            for timestamp, chunk, tag in reversed(self.history):
                if timestamp >= detected_at:
                    continue
                if timestamp <= used_until or timestamp < lower or (tag != generation and not (recover and tag is None)):
                    break
                preceding.append(chunk)
        preceding.reverse()
        return preceding

    def _run(self):
        self.processing_thread = threading.Thread(target=self._process, daemon=True,
                                                  name="Mio-Microphone-Processing")
        self.processing_thread.start()
        fault_reported = False
        while not self.closed.is_set():
            try:
                with sd.InputStream(device=self.device, samplerate=self.sample_rate,
                                    channels=input_channels(self.device, sd), dtype="float32", blocksize=self.block_samples) as stream:
                    self.error = ""
                    self.ready.set()
                    logging.info("Actual microphone stream latency: %.1f ms.", stream.latency * 1000)
                    while not self.closed.is_set():
                        if self._processing_error is not None:
                            exc = self._processing_error
                            self._processing_error = None
                            raise exc
                        chunk, overflow = stream.read(self.block_samples)
                        if overflow:
                            # A capture gap does not invalidate an already admitted reply.
                            # Keep the existing continuity check for any open utterance.
                            self.dropped_frames += 1
                            self.clear()
                            # The processing thread reports the loss; no logging in the read loop.
                        captured_at = time.monotonic()
                        state = self.capture_state() if self.capture_state is not None else None
                        side = self.mixer.choice
                        chunk = self.mixer.mix(chunk)
                        if self.mixer.choice != side:
                            logging.info("Microphone: voice taken from %s.", self.mixer.description())
                        self._offer_capture((captured_at, chunk, state, self._revision))
                        fault_reported = False
            except Exception as exc:
                self.error = str(exc)
                self.ready.clear()
                self.clear()
                if not fault_reported:
                    self.on_error(exc)
                    fault_reported = True
                self.closed.wait(1.0)
        self.ready.clear()

        self.processing_thread.join(timeout=2)

    def _process(self):
        while not self.closed.is_set():
            if not self.ready.is_set():
                self.closed.wait(.01)
                continue
            try:
                captured_at, chunk, state, revision = self.raw_frames.get(timeout=.1)
            except queue.Empty:
                continue
            retained = False
            try:
                if revision != self._revision:
                    continue
                if self.dropped_frames != self._logged_drops:
                    logging.warning("Audio capture: %s block(s) lost; capture continues, accepted reply kept.",
                                    self.dropped_frames)
                    self._logged_drops = self.dropped_frames
                raw_chunk = chunk.copy()
                # Independent gates/AEC states: preserve the Vosk branch.
                whisper_chunk = chunk
                rms = float(np.sqrt(np.mean(np.square(chunk))))
                if self.whisper_gate_rms_threshold > 0:
                    if rms >= self.whisper_gate_rms_threshold:
                        self.whisper_gate_open_until = captured_at + self.gate_hold_seconds
                    elif captured_at > self.whisper_gate_open_until:
                        whisper_chunk = np.zeros_like(chunk)
                if self.gate_rms_threshold > 0:
                    if rms >= self.gate_rms_threshold:
                        self.gate_open_until = captured_at + self.gate_hold_seconds
                    elif captured_at > self.gate_open_until:
                        chunk = np.zeros_like(chunk)
                gated_whisper_chunk = whisper_chunk.copy()
                if self.process_chunk is not None:
                    chunk, whisper_chunk = self.process_chunk(chunk, captured_at, whisper_chunk)
                with self.history_lock:
                    if revision != self._revision:
                        continue
                    self.whisper_onset_levels.append((captured_at,
                        self.whisper_gate_rms_threshold <= 0 or rms >= self.whisper_gate_rms_threshold))
                if revision != self._revision or not self.ready.is_set():
                    continue
                generation = (self.on_chunk(chunk, captured_at, state) if self.capture_state is not None
                              else self.on_chunk(chunk, captured_at))
                if revision != self._revision or not self.ready.is_set():
                    continue
                self._log_audio_levels(raw_chunk, gated_whisper_chunk, whisper_chunk, generation is not None)
                frame = (captured_at, whisper_chunk.copy(), generation)
                with self.history_lock:
                    if revision != self._revision or not self.ready.is_set():
                        continue
                    self.history.append(frame)
                    if generation is not None:
                        self.frames.put_nowait(frame)
                        retained = True
            except Exception as exc:
                self.error = str(exc)
                self.ready.clear()
                self.clear()
                self._processing_error = exc
            finally:
                if not retained:
                    self._slots.release()
