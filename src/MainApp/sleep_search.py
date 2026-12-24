"""« youtube cookie recipe » while Mio sleeps: commands with free words, which Vosk cannot write.

Vosk hears one of KEYS; only that sentence then goes to the speech-to-text. Mio stays asleep: nothing in the chat,
nothing in the memory. The last seconds of the microphone stay in RAM, never on disk.

The sentence begins where Vosk ended the one before, or where the last command was done: a room is never silent.
It ends when nobody has spoken for a moment: Vosk cuts at each short pause, people do not."""
import threading
import unicodedata
from collections import deque

import numpy as np

KEYS = {'youtube', 'google', 'video', 'chrome', 'firefox', 'text', 'message', 'write', 'open', 'favorite', 'favorites', 'texte', 'ouvre', 'favori', 'favoris'}  # without accents: Vosk writes « video » or « vidéo »
SECONDS = 15         # longest sentence kept
TOGETHER = 2.5       # parts closer than this are the same sentence
FINISHED = 1.1       # seconds without voice: the sentence is over
PATIENCE = 4.0       # at most, after the last words heard by Vosk, when the room stays noisy
VOICE = 0.35         # of the loudest part: below, it is the room


class SleepSearch:
    def __init__(self, rate, ready):
        """ready(sound, serial, line, dictated): called once the sentence is finished."""
        self.rate, self.ready, self.lock = rate, ready, threading.RLock()
        self.chunks, self.length = deque(), 0
        self.total = self.start = self.ended = self.voice = 0  # in samples: heard so far; this sentence; last words of Vosk; last voice
        self.levels, self.peak = deque(maxlen=8), 0.0
        self.parts, self.last, self.pending = [], float('-inf'), False
        self.limit = self.opened = None  # « zone de texte » said alone: time limit to begin the sentence, moment of the word
        self.serial = 0  # number of Stops said: a sentence sent before one of them is not done

    def add(self, chunk):
        with self.lock:
            self.chunks.append(chunk)
            self.length += len(chunk)
            self.total += len(chunk)
            while self.length > SECONDS * self.rate:
                self.length -= len(self.chunks.popleft())
            level = float(np.sqrt(np.mean(np.square(chunk, dtype=np.float64)))) if len(chunk) else 0.0
            self.peak = max(0.9995 * self.peak, level)
            self.levels.append(level)
            if sum(one > VOICE * self.peak for one in self.levels) >= 4:
                self.voice = self.total
            if self.limit is not None:
                if self.voice > self.opened:
                    if self.total - self.voice >= FINISHED * self.rate:
                        self.send(self.total)
                elif self.total >= self.limit:
                    self.send(None)
                else:
                    self.start = max(self.start, self.total - self.rate)  # one second before the voice is kept
            elif self.pending and (self.total - self.voice >= FINISHED * self.rate or self.total - self.ended >= PATIENCE * self.rate):
                self.send(self.total)

    def dictate(self, ago, wait):
        """« zone de texte », said ago seconds before: the next sentence is written, whatever it is."""
        with self.lock:
            self.start = self.ended = self.opened = self.voice = self.total - int(ago * self.rate)
            self.limit, self.pending, self.parts = self.total + int(wait * self.rate), True, []

    def heard(self, text, now):
        """What Vosk made of the last part of the sentence being said."""
        with self.lock:
            if self.limit is not None:
                return
            if now - self.last > TOGETHER:
                self.parts, self.start = [], self.ended
            self.last, self.ended = now, self.total
            self.parts += ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c)).split()
            self.pending = bool(KEYS.intersection(self.parts))

    def done(self):
        """A command has just been done: the next sentence begins here."""
        with self.lock:
            if self.pending:
                self.send(self.ended)
            self.parts, self.start, self.ended = [], self.total, self.total

    def empty(self):
        """A command has been done: nothing said before is kept."""
        with self.lock:
            self.chunks.clear()
            self.length, self.parts, self.pending, self.limit = 0, [], False, None
            self.start = self.ended = self.voice = self.total

    def send(self, end):
        dictated, self.limit, self.pending = self.limit is not None, None, False
        sound = None if end is None else self.sentence(end)
        if sound is not None or dictated:
            self.ready(sound, self.serial, self.line, dictated)

    @property
    def line(self):
        """Name of the line « Command » of the sentence being said."""
        return f'sleep-{self.start}'

    def cancel(self):
        """Stop: the sentence being said, or the one being written, is not done. True when there was one."""
        with self.lock:
            had = self.pending or bool(self.parts)
            self.pending, self.parts, self.start, self.ended = False, [], self.total, self.total
            self.serial += 1
            self.limit = None
            return had

    def sentence(self, end):
        if not self.chunks:
            return None
        sound = np.concatenate([np.asarray(c, dtype=np.float32).reshape(-1) for c in self.chunks])
        first = self.total - len(sound)
        sound = sound[max(0, self.start - first):max(0, end - first)]
        return sound if len(sound) >= self.rate // 2 else None
