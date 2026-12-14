"""Gives Mio's speech the voice of a slot, one whole sentence at a time."""
import logging
import math
from collections import OrderedDict

import numpy as np
import torch
from scipy.signal import resample_poly
from torch.nn import functional as F

from rvc import voices
from rvc.content import Content
from rvc.pitch import Pitch
from rvc.synthesizer import Voice

RATE = 16000                # of the analysis models
EDGE = 0.5                  # seconds of silence added on each side: the models are less accurate at the edges
KEPT = 3                    # voices kept in memory: Mio, GPT and Gemini
LOWEST, HIGHEST = 50, 1100  # hertz, range of the pitch steps used by the RVC training


def resample(samples, source, target):
    divisor = math.gcd(source, target)
    return resample_poly(samples, target // divisor, source // divisor).astype(np.float32) if source != target else samples


def pitch_steps(hertz):
    """Hertz -> 1 to 255 on the mel scale, 1 when nothing is voiced."""
    def mel(value):
        return 1127 * np.log(1 + value / 700)
    low, high = mel(LOWEST), mel(HIGHEST)
    steps = (1127 * torch.log(1 + hertz / 700) - low) * 254 / (high - low) + 1
    return steps.clamp(1, 255).round().long()


class Converter:
    def __init__(self, device):
        self.device = torch.device(device)
        self.content = Content(voices.MODELS / 'contentvec.pt').to(self.device)
        self.pitch = Pitch(voices.MODELS / 'rmvpe.pt').to(self.device)
        self.voices = OrderedDict()  # slot -> (date of the file, voice), the last used at the end

    def voice(self, slot):
        path = voices.model(slot)
        if not path.is_file():
            raise ValueError(f'Voice slot {slot} is empty. Choose an installed voice in Mio’s voice.')
        date = path.stat().st_mtime_ns
        if slot not in self.voices or self.voices[slot][0] != date:
            self.voices[slot] = date, Voice(torch.load(path, map_location='cpu', weights_only=True)).to(self.device)
            logging.info('Voice changer: slot %s loaded (%s).', slot, voices.read(slot)['name'])
        self.voices.move_to_end(slot)
        while len(self.voices) > KEPT:
            self.voices.popitem(last=False)
        return self.voices[slot][1]

    def prepare(self, slots):
        """Load these voices and run each once: the first real sentence does not wait."""
        for slot in slots:
            try:
                self.convert(np.zeros(RATE, dtype=np.float32), RATE, slot)
            except (OSError, ValueError, RuntimeError) as error:
                logging.warning('Voice changer: slot %s not prepared: %s', slot, error)

    @torch.inference_mode()
    def convert(self, samples, rate, slot):
        """Mono samples at any rate -> the same length at the same rate, in the voice of the slot."""
        voice, shift = self.voice(slot), voices.read(slot)['pitch']
        audio = np.pad(resample(samples, rate, RATE), int(EDGE * RATE))
        audio = torch.from_numpy(audio).to(self.device)
        content = self.content(audio[None], voice.width).float()
        content = F.interpolate(content.transpose(1, 2), scale_factor=2).transpose(1, 2)  # 50 -> 100 per second
        hertz = self.pitch(audio) * 2 ** (shift / 12)
        frames = min(content.shape[1], hertz.shape[0])
        result = voice(content[:, :frames], pitch_steps(hertz[None, :frames]), hertz[None, :frames]).cpu().numpy()
        result = resample(result, voice.rate, rate)[int(EDGE * rate):][:len(samples)]
        return np.pad(result, (0, len(samples) - len(result))).astype(np.float32)
