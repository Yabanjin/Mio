"""Volume of Mio's voice: a final gain after speech synthesis and voice changer, changed live from the chat bar."""
import threading

import numpy as np
from scipy.ndimage import minimum_filter1d, uniform_filter1d

MAXIMUM = 100    # end of the slider in the chat bar
LOUDEST = 12     # dB at 100: the quiet parts rise and the peaks stay, as on the radio
RANGE = 40       # dB between 100 and the bottom of the slider: each step sounds the same; 0 is silence
NORMAL = 70      # the voice as it was prepared, without boost
CEILING = 0.891  # -1 dBFS, same ceiling as the voice level balancing
LOOK = 0.02      # seconds: the limiter turns down before the peak and comes back as slowly


def clamp(percent):
    return max(0, min(MAXIMUM, int(round(float(percent)))))


def gain(percent):
    """Slider position -> multiplier, on a logarithmic scale."""
    return 10 ** ((LOUDEST - RANGE * (1 - percent / 100)) / 20) if percent > 0 else 0.0


def amplify(audio, percent, rate):
    """Apply the gain; the parts that would go over the ceiling are turned down smoothly, without distortion."""
    result = audio * np.float32(gain(percent))
    peaks = np.abs(result) if result.ndim == 1 else np.abs(result).max(axis=1)
    if not peaks.size or peaks.max() <= CEILING:
        return result
    window = max(3, int(rate * LOOK) | 1)
    needed = np.minimum(1, CEILING / np.maximum(peaks, 1e-9))
    turned = uniform_filter1d(minimum_filter1d(needed, 2 * window + 1), window).astype(np.float32)
    return result * (turned if result.ndim == 1 else turned[:, None])


class OutputVolume:
    def __init__(self, percent=NORMAL):
        self.percent = clamp(percent)
        self._lock = threading.Lock()
        self._source = self._playing = None
        self._rate = 44100

    def start(self, audio, rate):
        """Buffer to play. sounddevice reads it while it plays, so set() is heard at once."""
        with self._lock:
            self._source, self._rate = np.asarray(audio, dtype=np.float32), rate
            self._playing = amplify(self._source, self.percent, rate)
            return self._playing

    def set(self, percent):
        with self._lock:
            self.percent = clamp(percent)
            if self._playing is not None:
                self._playing[...] = amplify(self._source, self.percent, self._rate)

    def finish(self):
        with self._lock:
            self._source = self._playing = None
