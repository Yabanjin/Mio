"""Small local HTTP API for the cached French, English and Japanese MeloTTS voices."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
import os
from pathlib import Path
import threading
import re


ROOT = Path(__file__).resolve().parent
os.environ.setdefault("HF_HOME", str(ROOT / "hf_cache"))
os.environ.setdefault("HUGGINGFACE_HUB_CACHE", str(ROOT / "hf_cache" / "hub"))
os.environ.setdefault("TRANSFORMERS_CACHE", str(ROOT / "hf_cache" / "hub"))
os.environ.setdefault("TORCH_HOME", str(ROOT / "torch_cache"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

EXECUTION = json.loads((ROOT / "config" / "execution.json").read_text(encoding="utf-8"))
# No card chosen: the system decides (an empty value would hide every card).
if EXECUTION['gpu_uuid']:
    os.environ['CUDA_VISIBLE_DEVICES'] = EXECUTION['gpu_uuid']
if EXECUTION['device'] != 'cpu' and not re.fullmatch(r'cuda:\d+',EXECUTION['device']):
    raise ValueError('Melo device: cpu or cuda:N required (index among the visible GPUs).')
import numpy as np
import torch
for key in ('cpu_threads', 'cpu_interop_threads'):
    if type(EXECUTION[key]) is not int or EXECUTION[key] < 1:
        raise ValueError(key + ' must be a whole number of at least 1')
torch.set_num_threads(EXECUTION['cpu_threads'])
torch.set_num_interop_threads(EXECUTION['cpu_interop_threads'])
from melo.api import TTS


HOST = "127.0.0.1"
PORT = 9882
DEVICE = EXECUTION['device']
def speech_speeds():
    """Speed of each language's voice; an older file holds a single "speed" for all of them."""
    value = json.loads((ROOT / "config" / "vitesse.json").read_text(encoding="utf-8-sig"))
    return {code: float(value.get(language, value.get("speed", 1.0)))
            for code, language in (("FR", "French"), ("EN", "English"), ("JP", "Japanese"))}
SPEECH_SPEEDS = speech_speeds()
# A custom French voice is used when config/voix_fr.json exists; otherwise the official one when it is installed.
FR_SETTINGS = ROOT / 'config/voix_fr.json'
FR_VOICE = json.loads(FR_SETTINGS.read_text(encoding='utf-8-sig')) if FR_SETTINGS.is_file() else {'checkpoint_path': '', 'config_path': ''}
def french_voice_paths():
    values = [FR_VOICE[key].strip() for key in ('checkpoint_path', 'config_path')]
    if not any(values):
        return {}
    if not all(values):
        raise ValueError('French voice: fill in the model and its configuration together, or leave both empty for the official voice.')
    paths = [(Path(value) if Path(value).is_absolute() else ROOT / value) for value in values]
    for path in paths:
        if not path.is_file():
            raise FileNotFoundError('French voice file not found: ' + str(path))
    return {'ckpt_path': str(paths[0]), 'config_path': str(paths[1])}
MODELS = {"JP": TTS(language="JP", device=DEVICE), "EN": TTS(language="EN", device=DEVICE)}
SPEAKER_IDS = {"JP": MODELS["JP"].hps.data.spk2id["JP"], "EN": MODELS["EN"].hps.data.spk2id["EN-US"]}
def load_french(**paths):
    MODELS["FR"] = TTS(language="FR", device=DEVICE, **paths)
    SPEAKER_IDS["FR"] = MODELS["FR"].hps.data.spk2id["FR"]


try:
    try:
        load_french(**french_voice_paths())
    except Exception as exc:  # an added voice never prevents Mio from speaking
        if not any(FR_VOICE.values()):
            raise
        print(f"[ERROR MeloTTS] The added French voice did not load, the included one is used: {exc}", flush=True)
        FR_VOICE = {'checkpoint_path': '', 'config_path': ''}
        load_french()
except (OSError, AssertionError, ValueError) as exc:
    print(f"French voice not installed: French is read by the English voice. {exc}", flush=True)
# Voice changer (RVC), when it is on in Settings > General > Modules.
MODULES = json.loads((ROOT.parent / 'settings/modules.json').read_text(encoding='utf-8-sig'))
CONVERTER = None
if MODULES.get('voice_changer'):
    try:
        from rvc.converter import Converter
        CONVERTER = Converter(DEVICE)
    except Exception as exc:
        print(f"[ERROR MeloTTS] The voice changer did not load: {exc}", flush=True)
CONVERSION_LOCK = threading.Lock()
SAMPLE_RATE = int(MODELS["JP"].hps.data.sampling_rate)
SYNTHESIS_LOCK = threading.Lock()
AUTO_AUDIO = {}


def synthesize(text, language):
    """Called under SYNTHESIS_LOCK, including during startup warm-up."""
    cached = AUTO_AUDIO.get((text, language))
    if cached is not None:
        return cached
    audio_file = BytesIO()
    with torch.inference_mode():
        MODELS[language].tts_to_file(text, SPEAKER_IDS[language], audio_file,
                                    speed=SPEECH_SPEEDS[language], format="wav", quiet=True)
    return audio_file.getvalue()


def prepare_auto_responses():
    # Only fixed project replies are cached; ordinary LLM replies use no cache.
    for path in sorted((ROOT.parent / "MainApp" / "reponse_auto").glob("*/phrases.json")):
        try:
            config = json.loads(path.read_text(encoding="utf-8-sig"))
            if not config.get("cache", True):
                continue
            for segment in config.get("segments", [config]):
                if segment.get("language") != "Japanese":
                    continue
                # Match the text MainApp sends after its TTS cleaning.
                text = re.sub(r"\*.*?\*", "", segment["text"])
                text = re.sub(r"[^a-zA-Z0-9àâäéèêëîïôöùûüçÀÂÄÉÈÊËÎÏÔÖÙÛÜÇ ,.!?'’\u3040-\u30ff\u4e00-\u9faf]", " ", text)
                text = re.sub(r"\s+", " ", text).strip()
                if text:
                    with SYNTHESIS_LOCK:
                        AUTO_AUDIO[(text, "JP")] = synthesize(text, "JP")
        except Exception as exc:
            print(f"[WARNING] Preparing {path.name}: {exc}", flush=True)
    print(f"Automatic sentences prepared: {len(AUTO_AUDIO)} (kept in memory).", flush=True)


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path != "/health":
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        body = json.dumps(
            {"service": "MeloTTS", "voices": [{"EN": "EN-US"}.get(code, code) for code in sorted(MODELS)], "french_checkpoint": FR_VOICE['checkpoint_path'], "sample_rate": SAMPLE_RATE, "device": DEVICE, "voice_changer": CONVERTER is not None}
        ).encode("utf-8")
        self._send(200, body, "application/json; charset=utf-8")

    def convert(self) -> None:
        """Body: mono float32 samples. Headers: X-Rate (samples per second) and X-Slot. Same format back."""
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if CONVERTER is None or length < 4 or length > 100_000_000 or length % 4:
                raise ValueError("Voice changer off, or invalid sound")
            samples = np.frombuffer(self.rfile.read(length), dtype="<f4")
            with CONVERSION_LOCK:
                result = CONVERTER.convert(samples, int(self.headers["X-Rate"]), int(self.headers["X-Slot"]))
            self._send(200, result.astype("<f4").tobytes(), "application/octet-stream")
        except Exception as exc:
            print(f"[ERROR MeloTTS] Voice changer: {exc}", flush=True)
            self._send(500, str(exc).encode("utf-8", errors="replace"), "text/plain; charset=utf-8")

    def do_POST(self) -> None:
        if self.path == "/convert":
            return self.convert()
        if self.path != "/tts":
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 1_000_000:
                self._send(400, b"Invalid request size", "text/plain; charset=utf-8")
                return
            payload = json.loads(self.rfile.read(length))
            text = str(payload.get("text", "")).strip()
            language = str(payload.get("language", "JP")).upper()
            if not text:
                self._send(400, b"Text is required", "text/plain; charset=utf-8")
                return
            if len(text) > 2000:
                self._send(400, b"Text is too long", "text/plain; charset=utf-8")
                return
            if language == "FR" and "FR" not in MODELS:
                language = "EN"  # no French voice installed
            if language not in MODELS:
                self._send(400, b"Language must be FR, JP or EN", "text/plain; charset=utf-8")
                return

            with SYNTHESIS_LOCK:
                audio = synthesize(text, language)
            self._send(200, audio, "audio/wav")
        except (ValueError, json.JSONDecodeError) as exc:
            self._send(400, str(exc).encode("utf-8", errors="replace"), "text/plain; charset=utf-8")
        except Exception as exc:
            print(f"[ERROR MeloTTS] {exc}", flush=True)
            self._send(500, str(exc).encode("utf-8", errors="replace"), "text/plain; charset=utf-8")

    def log_message(self, fmt: str, *args) -> None:
        print(f"[MeloTTS] {self.address_string()} - {fmt % args}", flush=True)


def main() -> None:
    prepare_auto_responses()
    if CONVERTER is not None:  # the first sentence does not wait for the voice of its slot
        slots = json.loads((ROOT.parent / 'settings/online/rvc_voices.json').read_text(encoding='utf-8-sig'))
        CONVERTER.prepare(dict.fromkeys(slots.values()))
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"MeloTTS ready on http://{HOST}:{PORT} ({DEVICE}, {SAMPLE_RATE} Hz, models loaded)", flush=True)
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        MODELS.clear()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        print("MeloTTS server stopped; GPU memory released.", flush=True)


if __name__ == "__main__":
    main()
