"""Client for the isolated Speechbrain speaker-recognition service."""

from __future__ import annotations

import logging
import os
import subprocess
import threading
import time
from pathlib import Path

import requests


ROOT_DIR = Path(__file__).resolve().parent.parent
SERVICE_DIR = ROOT_DIR / "Speechbrain"
from service_python import service_python  # shared interpreter, or the one of the service
SERVICE_PYTHON = Path(service_python(SERVICE_DIR))
SERVICE_SCRIPT = SERVICE_DIR / "speaker_recognition_server.py"
PROFILE_FILE = SERVICE_DIR / "profiles.json"
MODEL_DIR = ROOT_DIR / "huggingface" / "speechbrain" / "spkrec-ecapa-voxceleb"
SERVICE_URL = os.getenv("MIO_SPEAKER_URL", "http://127.0.0.1:9010")
COMMAND_SCORE = 0.35  # words of half a second; the closest voice wins, everybody Mio knows may command
STOP_SCORE = 0.20  # “stop” and “sleep” while Mio talks: her sound mixes with the voice, and cutting her by mistake costs little
OWN_VOICE = {"Mio", "ミオ"}
SERVICE_LOG = ROOT_DIR / "logs" / "details" / "speechbrain.log"


class SpeakerRecognizer:
    """Start and call the dedicated local voice identification service."""

    def __init__(self):
        self._start_lock = threading.Lock()
        self.process = None

    def _service_ready(self) -> bool:
        try:
            response = requests.get(f"{SERVICE_URL}/health", timeout=2)
            return response.ok and response.json().get("service") == "Speechbrain"
        except requests.RequestException:
            return False

    def _start_service(self) -> bool:
        if self._service_ready():
            return True
        if not SERVICE_PYTHON.is_file() or not SERVICE_SCRIPT.is_file():
            logging.error(
                "Speaker recognition unavailable: Python or its service was not found. Reinstall Mio."
            )
            return False
        with self._start_lock:
            if self._service_ready():
                return True
            SERVICE_LOG.parent.mkdir(parents=True, exist_ok=True)
            log_file = SERVICE_LOG.open("a", encoding="utf-8")
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            try:
                child_env = os.environ.copy()
                temp_dir = SERVICE_DIR / "cache" / "tmp"
                temp_dir.mkdir(parents=True, exist_ok=True)
                child_env.update(HF_HOME=str(ROOT_DIR / "huggingface"), HF_HUB_OFFLINE="1",
                                 TORCH_HOME=str(SERVICE_DIR / "cache" / "torch"),
                                 TEMP=str(temp_dir), TMP=str(temp_dir))
                self.process = subprocess.Popen(
                    [
                        str(SERVICE_PYTHON),
                        "-u",
                        str(SERVICE_SCRIPT),
                        "--profiles",
                        str(PROFILE_FILE),
                        "--model-dir",
                        str(MODEL_DIR),
                    ],
                    cwd=str(ROOT_DIR),
                    stdin=subprocess.DEVNULL,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    creationflags=creation_flags,
                    close_fds=True,
                    env=child_env,
                )
                log_file.close()
            except OSError:
                log_file.close()
                logging.exception("Could not start the SpeechBrain service.")
                return False
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if self._service_ready():
                return True
            time.sleep(0.25)
        logging.error("The SpeechBrain service does not answer on %s.", SERVICE_URL)
        return False

    def warm_up(self) -> None:
        """Start the local service and load its model in the dedicated env."""
        if not self._start_service():
            return
        try:
            response = requests.post(f"{SERVICE_URL}/warmup", timeout=300)
            response.raise_for_status()
            health = requests.get(f"{SERVICE_URL}/health", timeout=2).json()
            logging.info("SpeechBrain %s (%s) ready; usable references: %s.",
                         health.get("device", "not reported"), health.get("gpu_uuid", "not reported"),
                         health.get("profiles", []))
        except requests.RequestException:
            logging.exception("SpeechBrain model not loaded.")

    def identify(self, audio_buffer) -> dict:
        started = time.monotonic()
        unknown = {
            "name": None,
            "role": "unknown",
            "prompt": None,
            "authorized": False,
            "score": 0.0,
            "names": [],
            "speakers": [],
        }
        if audio_buffer is None or not self._service_ready():
            return unknown
        try:
            audio_buffer.seek(0)
            response = requests.post(
                f"{SERVICE_URL}/identify",
                data=audio_buffer.read(),
                headers={"Content-Type": "audio/wav"},
                timeout=(0.5, 2.0),
            )
            response.raise_for_status()
            result = response.json()
            logging.info("SpeechBrain %.2f s: names=%s, best candidate=%s, similarity=%s, threshold=%s.",
                         time.monotonic() - started, result.get("names", []),
                         result.get("best_candidate"), result.get("best_similarity"), result.get("threshold"))
            for part in result.get("segments", []):
                if "level_db" in part:  # ReDimNet2: one line per voice, to follow a live test
                    logging.info("Voice %.1f-%.1f s (%.1f s of voice, %.0f dB): %s | closest %s %s, threshold %s, then %s.",
                                 part["start"], part["end"], part["voice_seconds"], part["level_db"], part["name"] or "UNKNOWN",
                                 part["candidate"], part["score"], part["threshold"], part["second"])
            audio_buffer.seek(0)
            return result
        except (requests.RequestException, ValueError):
            logging.warning("Speaker identification unavailable; text kept without a voice tag.")
            try:
                audio_buffer.seek(0)
            except (AttributeError, OSError, ValueError):
                pass
            return unknown

    def speaks_command(self, audio_buffer, minimum=COMMAND_SCORE):
        """(True or False, best score): is a Vosk command said by someone Mio knows? Vosk invents commands from noise,
        music or a television. The command is the last loud voice of the sound; it is short, so a close voice is
        enough. Without a working service or a recorded voice, the command is accepted."""
        result = self.identify(audio_buffer)
        if "segments" not in result or any("level_db" not in p for p in result["segments"]):
            return True, None  # no answer, no recorded voice, or the older engine
        parts = [p for p in result["segments"] if p["score"] is not None]
        if not parts:
            return False, None  # a click or a noise: nobody spoke
        loudest = max(p["level_db"] for p in parts)
        command = [p for p in parts if p["level_db"] >= loudest - 10][-1]
        close = (command["candidate"] not in OWN_VOICE and command["score"] >= minimum)
        return close, command["score"]

    def close(self):
        if self.process is not None and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()


SPEAKER_RECOGNIZER = SpeakerRecognizer()
