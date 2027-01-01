"""Local speaker verification service, isolated from MainApp's Python env.

Two voice models can run behind the same service and the same answers:
SpeechBrain ECAPA (the original one) and ReDimNet2. ``execution.json`` names
the one in use ("engine"); it is a backend choice, never shown to the user.
"""

from __future__ import annotations

import sys as _identity_sys
from pathlib import Path as _IdentityPath
_identity_sys.path.insert(0, str(_IdentityPath(__file__).resolve().parent.parent / 'MainApp'))
from identity_settings import PRIMARY_MODE

import argparse
import hashlib
import io
import json
import logging
import math
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

ROOT_DIR = Path(__file__).resolve().parent.parent
EXECUTION = json.loads(Path(__file__).with_name("execution.json").read_text(encoding="utf-8"))
# No card chosen: the system decides (an empty value would hide every card).
if EXECUTION["gpu_uuid"]:
    os.environ["CUDA_VISIBLE_DEVICES"] = EXECUTION["gpu_uuid"]
os.environ.setdefault("HF_HOME", str(ROOT_DIR / "huggingface"))
os.environ.setdefault("HF_HUB_OFFLINE", "1")

SAMPLE_RATE = 16000
MIN_PHRASE_SECONDS = 1.2
DEFAULT_MATCH_THRESHOLD = 0.72
ENGINES = ("speechbrain", "redimnet2")
# The only ReDimNet2 weights this service accepts (file name -> SHA-256), from
# https://github.com/PalabraAI/redimnet2/releases/tag/v1.0.0 (MIT licence).
REDIMNET2_WEIGHTS = {
    "b6-vb2+vox2+cnc2_v0-lm.pt": "287365f6f485b19e65e5176554f8f7123bfa8d85185f3d2c040eab51acec9868",
    "b6-vb2+vox2_v0-lm.pt": "e0a7d340a92f798720d1208949aa6a6bd0cddcb0ba7d4cec33596a17a484e6a2",
    "b6-vb2+vox2+cnc2_v0-ptn.pt": "295b968b39e846d8f4d4126bca51b1d409f765b90cc4478fdc5266ab5417a206",
}
REDIMNET2_DIR = ROOT_DIR / "huggingface" / "redimnet2"


def engine_name() -> str:
    engine = str(EXECUTION.get("engine", "speechbrain"))
    if engine not in ENGINES:
        raise ValueError("execution.json engine: speechbrain or redimnet2")
    return engine


def to_mono_16k(audio: np.ndarray, sample_rate: int) -> np.ndarray:
    audio = np.mean(audio, axis=1, dtype=np.float32) if audio.ndim > 1 else audio.astype(np.float32, copy=False)
    if sample_rate != SAMPLE_RATE:
        divisor = math.gcd(int(sample_rate), SAMPLE_RATE)
        audio = resample_poly(audio, SAMPLE_RATE // divisor, int(sample_rate) // divisor).astype(np.float32, copy=False)
    return np.ascontiguousarray(audio)


def read_audio(source) -> np.ndarray:
    audio, sample_rate = sf.read(source, dtype="float32", always_2d=True)
    return to_mono_16k(audio, sample_rate)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def unit(vector) -> np.ndarray:
    vector = np.asarray(vector, dtype=np.float32).reshape(-1)
    return vector / max(float(np.linalg.norm(vector)), 1e-12)


def load_speechbrain(model_dir: Path, device: str):
    """Original ECAPA model; returns embed(audio) -> unit vector."""
    import torch
    from speechbrain.inference.speaker import SpeakerRecognition
    from speechbrain.utils.fetching import LocalStrategy

    model = SpeakerRecognition.from_hparams(source=str(model_dir), savedir=str(model_dir),
                                            local_strategy=LocalStrategy.COPY_SKIP_CACHE,
                                            run_opts={"device": device})

    def embed(audio: np.ndarray) -> np.ndarray:
        waveform = torch.from_numpy(np.ascontiguousarray(audio)).unsqueeze(0)
        with torch.inference_mode():
            return unit(model.encode_batch(waveform, normalize=True).float().cpu().numpy())
    return embed


def load_redimnet2_model(weights: Path):
    """ReDimNet2 network from the vendored code (third_party, MIT) and pinned weights, on CPU."""
    import torch
    third_party = str(Path(__file__).resolve().parent / "third_party")
    if third_party not in _identity_sys.path:
        _identity_sys.path.insert(0, third_party)
    from redimnet2.redimnet2 import ReDimNet2Wrap

    expected = REDIMNET2_WEIGHTS.get(weights.name)
    if expected is None and not weights.name.startswith("adapted-"):
        raise ValueError(f"Unknown ReDimNet2 weights: {weights.name}")
    if not weights.is_file():
        raise FileNotFoundError(f"ReDimNet2 weights missing: {weights}")
    if expected is not None and sha256(weights) != expected:
        raise ValueError(f"ReDimNet2 weights damaged or replaced: {weights}. Download the v1.0.0 file again")
    try:
        checkpoint = torch.load(weights, map_location="cpu", weights_only=True)
    except Exception:
        if expected is None:
            raise  # a locally adapted file is always saved in the safe format
        # The release files keep a plain config dict next to the tensors; some torch
        # versions refuse it in safe mode. The file was checked byte for byte above.
        checkpoint = torch.load(weights, map_location="cpu", weights_only=False)
    model = ReDimNet2Wrap(**checkpoint["model_config"])
    result = model.load_state_dict(checkpoint["state_dict"])
    if result.missing_keys or result.unexpected_keys:
        raise RuntimeError(f"ReDimNet2 weights do not match the model: {result}")
    return model, checkpoint["model_config"]


LENGTH_STEP = SAMPLE_RATE // 4
LONGEST_SOUND = 8 * SAMPLE_RATE  # enough to name a voice


def on_grid(audio):
    """Sound repeated up to the next quarter of a second (half a second at least). The graphics card needs 0.2 s more
    for each length it has never seen: with few lengths, all prepared at startup, no phrase waits."""
    size = max(2 * LENGTH_STEP, math.ceil(len(audio) / LENGTH_STEP) * LENGTH_STEP)
    return audio if len(audio) == size else np.resize(audio, size)


def load_redimnet2(weights: Path, device: str, half: bool):
    import torch
    model, _config = load_redimnet2_model(weights)
    model.eval().to(device)
    use_half = half and str(device).startswith("cuda")  # keep half_precision false: the sound front-end stays in 32 bits and fails in 16
    if use_half:
        model.half()

    def embed(audio: np.ndarray) -> np.ndarray:
        waveform = torch.from_numpy(np.ascontiguousarray(on_grid(audio))).unsqueeze(0).to(device)
        with torch.inference_mode():
            return unit(model(waveform.half() if use_half else waveform).float().cpu().numpy())
    return embed


def release_unused_memory(limit=1_200_000_000):
    """Phrases of every length make PyTorch keep more and more graphics memory: give it back above this size."""
    import torch
    if torch.cuda.is_available() and torch.cuda.memory_reserved() > limit:
        torch.cuda.empty_cache()


def load_engine(model_dir: Path):
    """embed(audio) for the engine named in execution.json."""
    import torch
    if type(EXECUTION['cpu_threads']) is not int or EXECUTION['cpu_threads'] < 1:
        raise ValueError('cpu_threads: whole number, 1 or more')
    torch.set_num_threads(EXECUTION['cpu_threads'])
    if str(EXECUTION["device"]).startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError('Voice recognition asked for a graphics card that is not available; check the Graphics cards page')
    if engine_name() == "redimnet2":
        weights = REDIMNET2_DIR / str(EXECUTION.get("redimnet2_weights", "b6-vb2+vox2+cnc2_v0-lm.pt"))
        return load_redimnet2(weights, EXECUTION["device"], bool(EXECUTION.get("half_precision", False)))
    return load_speechbrain(model_dir, EXECUTION["device"])


def voice_pieces(audio, pause_seconds, longest_seconds):
    """[(start, end)] in samples: the sound between two short pauses; a long piece without pause (music behind the
    voice) is cut at its quietest moments. The pause level follows the loudness of the phrase."""
    hop = SAMPLE_RATE // 20
    count = len(audio) // hop
    if not count:
        return []
    levels = np.sqrt(np.mean(np.square(audio[:count * hop].reshape(count, hop), dtype=np.float64), axis=1))
    heard = levels >= max(0.001, 0.06 * float(np.percentile(levels, 98)))
    pause = max(1, round(pause_seconds * SAMPLE_RATE / hop))
    pieces, begin, last = [], None, None
    for i in np.flatnonzero(heard):
        if begin is None:
            begin = i
        elif i - last - 1 >= pause:
            pieces.append((begin, last + 1))
            begin = i
        last = i
    if begin is not None:
        pieces.append((begin, last + 1))
    longest, shortest = round(longest_seconds * SAMPLE_RATE / hop), SAMPLE_RATE // hop
    ready = []
    while pieces:
        begin, end = pieces.pop(0)
        if end - begin > longest and longest >= 2 * shortest:
            middle = begin + shortest + int(np.argmin(levels[begin + shortest:min(begin + longest, end - shortest)]))
            ready.append((begin, middle))
            pieces.insert(0, (middle, end))
        else:
            ready.append((begin, end))
    return [(int(a) * hop, int(b) * hop) for a, b in ready]


class SpeakerRecognizer:
    def __init__(self, profile_file: Path, model_dir: Path, embed=None, validate=True,
                 window_seconds: float | None = None, step_seconds: float | None = None):
        self.profile_file = profile_file
        self.model_dir = model_dir
        self._lock = threading.Lock()
        self._embed = embed  # given by the tests; otherwise loaded from execution.json
        self._validate = validate
        self._profiles = []
        self._profile_stamp = None
        self.threshold = DEFAULT_MATCH_THRESHOLD
        # window_seconds 0 = the whole phrase at once (one person speaks at a time). min_phrase_seconds: shorter
        # phrases stay without a name; references always need MIN_PHRASE_SECONDS.
        seconds = EXECUTION.get("window_seconds", 3.0) if window_seconds is None else window_seconds
        self.window = int(SAMPLE_RATE * float(seconds))
        self.step = int(SAMPLE_RATE * float(EXECUTION.get("step_seconds", 2.0) if step_seconds is None else step_seconds))
        self.shortest = int(SAMPLE_RATE * float(EXECUTION.get("min_phrase_seconds", MIN_PHRASE_SECONDS)))
        if self.shortest < SAMPLE_RATE * 0.3 or (self.window and self.window < self.shortest) or self.step <= 0:
            raise ValueError("min_phrase_seconds: 0.3 or more; window_seconds: 0 (whole phrase) or at least min_phrase_seconds; step_seconds: above 0")
        # ReDimNet2: cut at short pauses, join the neighbours that share a voice, then name each group with a
        # threshold that depends on its length.
        self.by_voice = embed is None and engine_name() == "redimnet2"
        if self.by_voice:
            curve = sorted((float(seconds), float(value)) for seconds, value in EXECUTION["phrase_thresholds"].items())
            if not curve or curve[0][0] <= 0 or any(not -1 <= value <= 1 for _, value in curve):
                raise ValueError("phrase_thresholds: {seconds: score from -1 to 1}")
            self.curve = np.log([seconds for seconds, _ in curve]), np.array([value for _, value in curve])
            self.pause, self.same_voice = float(EXECUTION["pause_seconds"]), float(EXECUTION["same_voice"])
            self.longest = float(EXECUTION["longest_piece_seconds"])
            # A named voice must also be this far ahead of the second one: it allows lower thresholds (another
            # language, a tired voice) without more false names.
            self.gap = float(EXECUTION.get("second_voice_gap", 0.0))
            if not 0 <= self.gap <= 1:
                raise ValueError("second_voice_gap: 0 to 1")
            if self.pause <= 0 or self.longest < 2 or not -1 <= self.same_voice <= 1:
                raise ValueError("pause_seconds: above 0; longest_piece_seconds: 2 or more; same_voice: -1 to 1")

    @property
    def ready(self):
        return self._embed is not None

    def load(self):
        if self._embed is not None:
            with self._lock:
                self._refresh_profiles()
            return
        with self._lock:
            if self._embed is not None:
                return
            self._embed = load_engine(self.model_dir)
            self._refresh_profiles()
            if self.by_voice:
                noise = np.random.default_rng(0).normal(0, 0.01, LONGEST_SOUND).astype(np.float32)
                for size in range(2 * LENGTH_STEP, LONGEST_SOUND + 1, LENGTH_STEP):  # see on_grid
                    self._embed(noise[:size])
            logging.info("Speaker recognition ready (%s); profiles loaded: %s", engine_name(),
                         ", ".join(p["name"] for p in self._profiles) or "none")

    def _refresh_profiles(self):
        config = json.loads(self.profile_file.read_text(encoding="utf-8-sig"))
        stamp = [self.profile_file.stat().st_mtime_ns]
        for entry in config.get("profiles", []):
            for reference in entry.get("reference_files", []):
                path = self.profile_file.parent / reference
                stat = path.stat() if path.is_file() else None
                stamp.append((str(path), stat.st_size if stat else 0, stat.st_mtime_ns if stat else 0))
        if stamp != self._profile_stamp:
            self._profiles = self._read_profiles(config)
            self._profile_stamp = stamp
            logging.info("Usable references: %s", [p["name"] for p in self._profiles])

    def _read_profiles(self, config):
        if self._validate:
            from reglages_audio import profiles as validate_capture_profiles
            validate_capture_profiles(config)
        profiles = []
        for entry in config.get("profiles", []):
            if not entry.get("authorized", False):
                continue
            references = []
            for reference in entry.get("reference_files", []):
                path = (self.profile_file.parent / reference).resolve()
                if not path.is_file():
                    logging.warning("Voice reference not found: %s", path)
                    continue
                try:
                    audio = read_audio(path)
                    if audio.size < int(SAMPLE_RATE * MIN_PHRASE_SECONDS):
                        logging.warning("Voice reference too short: %s", path)
                        continue
                    if self.by_voice:  # long recording: average of parts of 8 seconds at most
                        parts = np.array_split(audio, max(1, math.ceil(audio.size / LONGEST_SOUND)))
                        references.append(unit(np.mean([self._embed(part) for part in parts], axis=0)))
                    else:
                        references.append(self._embed(audio))
                except Exception:
                    logging.exception("Voice reference unreadable: %s", path)
            if references:
                profiles.append(
                    {
                        "name": str(entry["name"]),
                        "role": str(entry.get("role", "adult")),
                        "prompt": str(entry.get("prompt", PRIMARY_MODE)),
                        "threshold": entry.get("match_threshold"),
                        "references": np.stack(references).astype(np.float32),
                    }
                )
        self.threshold = float(config.get("match_threshold", DEFAULT_MATCH_THRESHOLD))
        return profiles

    def _threshold_of(self, profile):
        return self.threshold if profile.get("threshold") is None else float(profile["threshold"])

    def _length_threshold(self, profile, seconds):
        """ReDimNet2 score needed for this length. A profile's own threshold is the one of its long phrases."""
        shared = float(np.interp(np.log(max(seconds, 0.1)), *self.curve))
        own = profile.get("threshold")
        return shared if own is None else shared + float(own) - float(self.curve[1][-1])

    def _voice_groups(self, audio):
        """[(pieces, voice print or None)]: neighbouring pieces of the phrase joined while they share a voice."""
        shortest = 0.3 * SAMPLE_RATE
        groups = [[piece] for piece in voice_pieces(audio, self.pause, self.longest)]
        size = lambda group: sum(end - start for start, end in group)
        prints = [self._embed(audio[g[0][0]:g[0][1]][:LONGEST_SOUND]) if size(g) >= shortest else None for g in groups]
        joined = [False] * len(groups)
        while len(groups) > 1:
            best = None
            for i in range(len(groups) - 1):
                if prints[i] is None or prints[i + 1] is None:
                    # Too short to judge: goes with its nearest neighbour.
                    close = 1.0 - (groups[i + 1][0][0] - groups[i][-1][1]) / SAMPLE_RATE
                else:
                    close = float(prints[i] @ prints[i + 1])
                    short = min(size(groups[i]), size(groups[i + 1])) / SAMPLE_RATE
                    if close < self.same_voice - 0.15 * max(0.0, 1.0 - short):
                        continue
                if best is None or close > best[0]:
                    best = close, i
            if best is None:
                break
            i = best[1]
            a, b = prints[i], prints[i + 1]
            if a is None or b is None:
                both = a if b is None else b
                if both is None and size(groups[i]) + size(groups[i + 1]) >= shortest:
                    both = self._embed(np.concatenate([audio[x:y] for x, y in groups[i] + groups[i + 1]]))
            else:  # quick average to keep joining; the final print is computed on the sound itself
                both = unit(a * size(groups[i]) + b * size(groups[i + 1]))
            groups[i:i + 2], prints[i:i + 2], joined[i:i + 2] = [groups[i] + groups[i + 1]], [both], [True]
        for i, group in enumerate(groups):
            if joined[i] and prints[i] is not None:
                sound = np.concatenate([audio[x:y] for x, y in group])
                prints[i] = self._embed(sound[:LONGEST_SOUND])
        return list(zip(groups, prints))

    def _identify_voices(self, audio):
        """(named profiles, segments): one segment per voice group, with what the live log needs."""
        found, segments = {}, []
        for group, query in self._voice_groups(audio):
            seconds = sum(end - start for start, end in group) / SAMPLE_RATE
            level = float(np.sqrt(np.mean(np.square(audio[group[0][0]:group[-1][1]], dtype=np.float64))))
            segment = {"start": round(group[0][0] / SAMPLE_RATE, 2), "end": round(group[-1][1] / SAMPLE_RATE, 2),
                       "voice_seconds": round(seconds, 2), "level_db": round(20 * math.log10(max(level, 1e-6)), 1),
                       "name": None, "candidate": None, "score": None, "second": None, "threshold": None}
            # min_phrase_seconds of real voice to be named: a short noise must never let an invented text through.
            if query is not None:
                scores = sorted(((float(np.max(p["references"] @ query)), i) for i, p in enumerate(self._profiles)), reverse=True)
                score, index = scores[0]
                best = self._profiles[index]
                threshold = self._length_threshold(best, seconds)
                segment.update(candidate=best["name"], score=round(score, 4), threshold=round(threshold, 4),
                               second=[self._profiles[scores[1][1]]["name"], round(scores[1][0], 4)] if len(scores) > 1 else None)
                if seconds >= self.shortest / SAMPLE_RATE and score >= threshold and (len(scores) < 2 or score - scores[1][0] >= self.gap):
                    segment["name"] = best["name"]
                    if score > found.get(best["name"], {}).get("score", -1):
                        found[best["name"]] = {**{k: v for k, v in best.items() if k != "references"}, "score": score}
            segments.append(segment)
        return found, segments

    def identify(self, wav_data: bytes) -> dict:
        unknown = {
            "name": None,
            "role": "unknown",
            "prompt": None,
            "authorized": False,
            "score": 0.0,
            "names": [],
            "speakers": [],
        }
        audio = read_audio(io.BytesIO(wav_data))
        with self._lock:
            self._refresh_profiles()
            if audio.size < self.shortest or not self._profiles:
                return unknown
            found = {}
            segments = []  # who speaks when: one entry per window, for the open microphone
            diagnostic_best = None
            if self.by_voice:
                found, segments = self._identify_voices(audio)
                judged = [s for s in segments if s["candidate"]]
                best = max(judged, key=lambda s: s["score"], default=None)
                diagnostics = {"best_candidate": best["candidate"] if best else None,
                               "best_similarity": best["score"] if best else None,
                               "threshold": best["threshold"] if best else None, "segments": segments}
                release_unused_memory()
                return self._answer(unknown, found, diagnostics)
            # Short overlapping windows give global names, plus a name per window.
            whole = not self.window
            for offset in (0,) if whole else range(0, audio.size, self.step):
                window = audio if whole else audio[offset:offset + self.window]
                if window.size < self.shortest:
                    continue
                query = self._embed(window)
                best = None
                for profile in self._profiles:
                    score = float(np.max(profile["references"] @ query))
                    if best is None or score > best["score"]:
                        best = {k: v for k, v in profile.items() if k != "references"}
                        best["score"] = score
                if diagnostic_best is None or best["score"] > diagnostic_best["score"]:
                    diagnostic_best = best
                # Closest profile, compared with its own threshold (general one when empty).
                matched = best["score"] >= self._threshold_of(best)
                segments.append({"start": round(offset / SAMPLE_RATE, 2),
                                 "end": round((offset + window.size) / SAMPLE_RATE, 2),
                                 "name": best["name"] if matched else None,
                                 "score": round(best["score"], 4)})
                if matched and best["score"] > found.get(best["name"], {}).get("score", -1):
                    found[best["name"]] = best
        diagnostics = {"best_candidate": diagnostic_best["name"] if diagnostic_best else None,
                       "best_similarity": round(diagnostic_best["score"], 4) if diagnostic_best else None,
                       "threshold": self._threshold_of(diagnostic_best) if diagnostic_best else self.threshold,
                       "segments": segments}
        return self._answer(unknown, found, diagnostics)

    @staticmethod
    def _answer(unknown, found, diagnostics):
        if not found:
            return {**unknown, **diagnostics}
        speakers = list(found.values())
        family = [p for p in speakers if p["role"] != "assistant"]
        chosen = next((p for p in family if p["role"] == "child"), family[0] if family else speakers[0])
        return {**chosen, **diagnostics, "authorized": bool(family), "names": [p["name"] for p in speakers],
                "speakers": speakers}


class ServiceHandler(BaseHTTPRequestHandler):
    recognizer: SpeakerRecognizer
    # One lasting thread for the model: the graphics library prepares itself again in every new thread (about 1 s).
    model_thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix="voice-model")

    def log_message(self, fmt, *args):
        logging.info("%s - %s", self.address_string(), fmt % args)

    def _json(self, status: int, payload: dict):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self._json(200, {"service": "Speechbrain", "engine": engine_name(), "ready": self.recognizer.ready,
                             "device": EXECUTION["device"], "gpu_uuid": EXECUTION["gpu_uuid"],
                             "profiles": [p["name"] for p in self.recognizer._profiles]})
            return
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/warmup":
            try:
                self.model_thread.submit(self.recognizer.load).result()
                self._json(200, {"ready": True})
            except Exception:
                logging.exception("Voice model failed to load")
                self._json(503, {"ready": False, "error": "model unavailable"})
            return
        if self.path != "/identify":
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 20 * 1024 * 1024:
                self._json(400, {"error": "invalid audio size"})
                return
            data = self.rfile.read(length)
            self.model_thread.submit(self.recognizer.load).result()
            result = self.model_thread.submit(self.recognizer.identify, data).result()
            self._json(200, result)
        except Exception:
            logging.exception("Voice identification failed")
            self._json(500, {"error": "identification failed"})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profiles", required=True, type=Path)
    parser.add_argument("--model-dir", required=True, type=Path)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=9010, type=int)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    ServiceHandler.recognizer = SpeakerRecognizer(args.profiles, args.model_dir)
    server = ThreadingHTTPServer((args.host, args.port), ServiceHandler)
    logging.info("Speaker recognition listening on http://%s:%s (%s)", args.host, args.port, engine_name())
    server.serve_forever()


if __name__ == "__main__":
    main()
