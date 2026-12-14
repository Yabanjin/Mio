"""Read audio frames from MainApp and emit recognized interruption commands.

Vosk owns its model and Python environment, while MainApp remains the only
process that opens the microphone. The pipe protocol is a 4-byte little-endian
frame length followed by mono PCM16 audio; control lengths 1 and 2 report
playback active or inactive without clearing the utterance, while 0 resets.
"""

from __future__ import annotations

import json
import math
import os
import re
import struct
import sys
import time
import unicodedata
from collections import deque
from difflib import SequenceMatcher
from pathlib import Path

from vosk import KaldiRecognizer, Model as VoskModel


HERE = Path(__file__).resolve().parent
# One command model per language of the interface; the other one is used when a language is not installed.
MODEL_PATHS = {"en": HERE / "models/vosk-model-small-en-us-0.15", "fr": HERE / "vosk_model"}
TRIGGER_DIR = HERE.parent / "MainApp" / "trigger"
TRIGGER_GROUPS = (
    ("wake_up", "wake"),
    ("mise_en_sommeil", "pause"),
    ("couper_la_parole", "stop"),
    ("interrompre_mode_femme", "flirt"),
    ("fin_mode_enfant", "child_exit"),
)
SAMPLE_RATE = 16000
MAX_FRAME_BYTES = 64_000
TRIGGER_COOLDOWN_SECONDS = 1.0
# Trigger filters (input level is normalized: 1.0 means full scale).
# Raise these slightly to make commands stricter; lower them if normal speech
# is rejected. The level uses a rolling 500 ms window from the amplified VB input.
TRIGGER_FILTERS = json.loads((HERE / "seuils.json").read_text(encoding="utf-8-sig"))
sys.path.insert(0, str(HERE.parent / 'MainApp'))
from reglages_audio import vosk as validate_capture_vosk
validate_capture_vosk(TRIGGER_FILTERS)
MIN_TRIGGER_RMS = float(TRIGGER_FILTERS["min_trigger_rms"])
PAUSE_MIN_TRIGGER_RMS = float(TRIGGER_FILTERS["pause_min_trigger_rms"])
MIN_TRIGGER_ACOUSTIC_CONFIDENCE = float(TRIGGER_FILTERS["min_acoustic_confidence_percent"])
MIN_TRIGGER_TEXT_MATCH = float(TRIGGER_FILTERS["min_text_match"])
WAKE_MIN_TEXT_MATCH = float(TRIGGER_FILTERS["wake_min_text_match"])
RMS_WINDOW_FRAMES = 5
# Commands are decided only on the final complete Vosk result; partial results never trigger.
PLAYBACK_INTERRUPT_MIN_RMS = float(TRIGGER_FILTERS["playback_interrupt_min_rms"])
PLAYBACK_INTERRUPT_MIN_CONFIDENCE = float(TRIGGER_FILTERS["playback_interrupt_min_acoustic_confidence_percent"])
if not (0 < MIN_TRIGGER_RMS <= 1 and 0 < PAUSE_MIN_TRIGGER_RMS <= 1
        and 0 <= MIN_TRIGGER_ACOUSTIC_CONFIDENCE <= 100
        and 0 < PLAYBACK_INTERRUPT_MIN_RMS <= 1
        and 0 < MIN_TRIGGER_TEXT_MATCH <= 1
        and 0 < WAKE_MIN_TEXT_MATCH <= 1
        and 0 <= PLAYBACK_INTERRUPT_MIN_CONFIDENCE <= 100):
    raise ValueError("Invalid Vosk thresholds in seuils.json")


def model_path() -> Path:
    """The installed command model for the interface language."""
    settings = HERE.parent / "settings/components/language.json"
    language = json.loads(settings.read_text(encoding="utf-8-sig"))["interface_language"]
    found = [path for path in (MODEL_PATHS.get(language), *MODEL_PATHS.values()) if path and path.is_dir()]
    if not found:
        raise FileNotFoundError("No voice command model in VoskServer. Run the Mio installer again: your settings are kept.")
    return found[0]


def normalize(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold())
    without_marks = "".join(char for char in folded if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", without_marks).strip()


def load_trigger_phrases() -> tuple[str, ...]:
    """Load editable trigger phrases from MainApp's four command folders."""
    phrases = []
    for folder, category in TRIGGER_GROUPS:
        trigger_file = TRIGGER_DIR / folder / "phrases.txt"
        if not trigger_file.is_file():
            raise FileNotFoundError(f"Command list not found: {trigger_file}")
        for line in trigger_file.read_text(encoding="utf-8-sig").splitlines():
            phrase = line.split("#", maxsplit=1)[0].strip()
            if phrase:
                normalized = normalize(phrase)
                if normalized:
                    phrases.append((normalized, category))
    for phrase in json.loads(os.environ.get('MIO_PROVIDER_COMMANDS', '[]')):
        phrases.append((normalize(phrase), 'provider'))
    if not phrases:
        raise ValueError(f"No command configured in {TRIGGER_DIR}")
    return tuple(phrases)


NORMALIZED_TRIGGERS = load_trigger_phrases()
PRONUNCIATION_COMMANDS = {}


def read_exact(stream, size: int) -> bytes | None:
    data = bytearray()
    while len(data) < size:
        part = stream.read(size - len(data))
        if not part:
            return None
        data.extend(part)
    return bytes(data)


def emit(event_type: str, **values: object) -> None:
    message = {"type": event_type, **values}
    sys.stdout.write(json.dumps(message, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def best_trigger_match(text: str) -> tuple[str, str, float, int] | None:
    """Compare the entire utterance, never a command-shaped suffix."""
    words = normalize(text).split()
    if not words or 'unk' in words:
        return None
    candidate = ' '.join(words)
    best_match = None
    best_score = 0.0
    for phrase, category in NORMALIZED_TRIGGERS:
        if len(words) != len(phrase.split()):
            continue
        score = SequenceMatcher(None, candidate, phrase).ratio()
        if score > best_score:
            best_match = (category, phrase, score, len(words))
            best_score = score
    return best_match


def matching_trigger(text: str) -> tuple[str, str, float] | None:
    """Accept the closest command when its text resemblance clears the threshold."""
    if TRIGGER_FILTERS.get("exact_command_only", False):
        normalized = normalize(text)
        for phrase, category in NORMALIZED_TRIGGERS:
            if normalized == phrase:
                return category, PRONUNCIATION_COMMANDS.get(phrase, phrase), 1.0
        # Sleep and wake require the complete configured command, without unknown words.
        return None
    best_match = best_trigger_match(text)
    if not best_match:
        return None

    category, phrase, score, _matched_word_count = best_match
    if category in ('stop', 'pause') and normalize(text) != phrase:
        return None  # Stop/sleep must be isolated, never a suffix or surrounded by [unk].
    threshold = WAKE_MIN_TEXT_MATCH if category in ("wake", "provider") else MIN_TRIGGER_TEXT_MATCH
    if category in ("wake", "provider"):
        # While Mio sleeps, ordinary speech must not wake her just because its
        # last word resembles part of a wake phrase. Require at least two
        # recognized words and a near-exact match to the configured phrase.
        if len(normalize(text).split()) < 2:
            return None

    if score >= threshold:
        return category, PRONUNCIATION_COMMANDS.get(phrase, phrase), score
    return None


def matching_playback_interruption(text: str) -> tuple[str, str, float] | None:
    """Playback never relaxes the isolated stop-command requirement."""
    normalized = normalize(text)
    for phrase, category in NORMALIZED_TRIGGERS:
        if category == 'stop' and normalized == phrase:
            return category, PRONUNCIATION_COMMANDS.get(phrase, phrase), 1.0
    return None


def describe_sample(text: str, result: dict) -> dict[str, object]:
    """Return readable lexical-match and Vosk word-confidence diagnostics."""
    best_match = best_trigger_match(text)
    best_phrase = best_match[1] if best_match else ""
    best_score = best_match[2] if best_match else 0.0
    best_word_count = best_match[3] if best_match else 1

    word_results = result.get("result") or []
    confidences = [
        float(word["conf"])
        for word in word_results[-best_word_count:]
        if isinstance(word, dict) and word.get("conf") is not None
    ]
    acoustic_confidence = (
        round(sum(confidences) / len(confidences) * 100)
        if confidences
        else None
    )
    return {
        "candidate": best_phrase,
        "match_percent": round(best_score * 100),
        "acoustic_percent": acoustic_confidence,
    }


def pcm_rms(pcm: bytes) -> float:
    """Return normalized RMS amplitude for little-endian PCM16 audio."""
    sample_count = len(pcm) // 2
    if not sample_count:
        return 0.0
    squared_total = sum(
        sample * sample for (sample,) in struct.iter_unpack("<h", pcm[: sample_count * 2])
    )
    return math.sqrt(squared_total / sample_count) / 32768.0


def recent_rms_level(levels: deque[float]) -> float:
    """Combine recent frame RMS values over the configured rolling window."""
    if not levels:
        return 0.0
    return math.sqrt(sum(level * level for level in levels) / len(levels))


def main() -> int:
    global NORMALIZED_TRIGGERS
    print(
        "[Vosk] Active commands: "
        + ", ".join(phrase for phrase, _category in NORMALIZED_TRIGGERS),
        file=sys.stderr,
        flush=True,
    )
    print(
        f"[Vosk] Command thresholds: RMS >= {MIN_TRIGGER_RMS:.3f} "
        f"({MIN_TRIGGER_RMS * 100:.1f}%); text match >= "
        f"{MIN_TRIGGER_TEXT_MATCH * 100:.0f}%; final confidence >= "
        f"{MIN_TRIGGER_ACOUSTIC_CONFIDENCE}%",
        file=sys.stderr,
        flush=True,
    )
    model = VoskModel(str(model_path()))
    # The vocabulary may not contain the acronym GPT. Use pronounceable
    # lexicon words in the decoder, then return the original editable command.
    # Matching remains on the complete phrase, with existing confidence/RMS gates.
    pronunciation_grammar = []
    aliases = []
    for phrase, category in NORMALIZED_TRIGGERS:
        if category != 'provider' or 'gpt' not in phrase.split():
            continue
        if model.vosk_model_find_word('gpt') >= 0:
            continue
        for pronunciation in ("gee pee tee", "j'ai pété", 'gé pé té', 'g p t', "j'ai péter"):
            spoken = re.sub(r'\bgpt\b', pronunciation, phrase)
            if not all(model.vosk_model_find_word(word) >= 0 for word in spoken.split()):
                continue
            normalized = normalize(spoken)
            if normalized in PRONUNCIATION_COMMANDS:
                continue
            if any(existing == normalized for existing, _ in NORMALIZED_TRIGGERS):
                continue
            PRONUNCIATION_COMMANDS[normalized] = phrase
            aliases.append((normalized, category))
            pronunciation_grammar.append(spoken)
            print('[Vosk] GPT pronunciation: ' + spoken + ' -> ' + phrase, file=sys.stderr, flush=True)
    NORMALIZED_TRIGGERS = (*NORMALIZED_TRIGGERS, *aliases)
    if not pronunciation_grammar and model.vosk_model_find_word('gpt') < 0:
        print('[Vosk] GPT is not in the vocabulary and no compatible pronunciation was found. GPT commands work in writing only.',
              file=sys.stderr, flush=True)
    # A small command grammar keeps the model focused on wake/stop
    # phrases instead of decoding unrestricted sentences while Mio is idle.
    command_grammar = json.dumps(
        [phrase for phrase, category in NORMALIZED_TRIGGERS
         if category != 'provider' or all(model.vosk_model_find_word(word) >= 0
                                          for word in phrase.split())] + pronunciation_grammar + ["[unk]"],
        ensure_ascii=False,
    )
    recognizer = KaldiRecognizer(model, SAMPLE_RATE, command_grammar)
    recognizer.SetWords(True)
    recognizer.SetPartialWords(True)
    last_trigger_at = 0.0
    last_partial_text = ""
    last_partial_command = ""
    stable_partial_frames = 0
    recent_levels: deque[float] = deque(maxlen=RMS_WINDOW_FRAMES)
    utterance_peak_level = 0.0
    assistant_playing = False
    emit("ready")

    while True:
        header = read_exact(sys.stdin.buffer, 4)
        if header is None:
            return 0

        frame_size = struct.unpack("<I", header)[0]
        if frame_size in (0, 1, 2):
            if frame_size:
                assistant_playing = frame_size == 1
                # Audio and hypotheses span TTS segment boundaries. A playback
                # status update must not erase a Stop currently being spoken.
                continue
            recognizer.Reset()
            last_partial_text = ""
            last_partial_command = ""
            stable_partial_frames = 0
            recent_levels.clear()
            utterance_peak_level = 0.0
            continue
        if frame_size > MAX_FRAME_BYTES or frame_size % 2:
            print(f"[Vosk] Invalid audio block size: {frame_size}", file=sys.stderr, flush=True)
            return 2

        pcm = read_exact(sys.stdin.buffer, frame_size)
        if pcm is None:
            return 0
        recent_levels.append(pcm_rms(pcm))
        level = recent_rms_level(recent_levels)
        level_percent = round(level * 100, 2)
        # Keep the strongest recent speech level until Vosk finalizes. Its
        # endpoint arrives after silence, so the instantaneous RMS alone is 0.
        utterance_peak_level = max(utterance_peak_level, level)

        # Vosk buffers the utterance until its endpoint. Partials are diagnostics
        # only, including Stop during playback and every provider/wake command.
        if recognizer.AcceptWaveform(pcm):
            result = json.loads(recognizer.Result())
            recognized_text = result.get("text", "")
        else:
            partial_result = json.loads(recognizer.PartialResult())
            partial_text = partial_result.get("partial", "")
            if partial_text and partial_text != last_partial_text:
                last_partial_text = partial_text
                emit("transcript", text=partial_text, final=False,
                     blocked_reason="Wait for the complete Vosk sentence; never a partial command.",
                     **describe_sample(partial_text, {"result": partial_result.get("partial_result", [])}))
            continue

        last_partial_text = ""
        now = time.monotonic()
        if recognized_text:
            trigger_match = matching_trigger(recognized_text)
            if assistant_playing and (not trigger_match or trigger_match[0] != "stop"):
                playback_stop = matching_playback_interruption(recognized_text)
                if playback_stop is not None:
                    trigger_match = playback_stop
            ignored_sleep_during_playback = False  # Sleep is valid for every active provider.
            diagnostics = describe_sample(recognized_text, result)
            acoustic_percent = diagnostics.get("acoustic_percent")
            decision_level = max(level, utterance_peak_level)
            decision_level_percent = round(decision_level * 100, 2)
            required_rms = (
                PLAYBACK_INTERRUPT_MIN_RMS
                if assistant_playing and trigger_match and trigger_match[0] == "stop"
                else PAUSE_MIN_TRIGGER_RMS
                if trigger_match and trigger_match[0] == "pause"
                else MIN_TRIGGER_RMS
            )
            level_ok = decision_level >= required_rms
            required_confidence = MIN_TRIGGER_ACOUSTIC_CONFIDENCE
            if assistant_playing and trigger_match:
                if trigger_match[0] == "stop":
                    required_confidence = PLAYBACK_INTERRUPT_MIN_CONFIDENCE
            confidence_ok = (
                acoustic_percent is not None
                and acoustic_percent >= required_confidence
            )
            if (
                trigger_match
                and level_ok
                and confidence_ok
                and now - last_trigger_at >= TRIGGER_COOLDOWN_SECONDS
            ):
                kind, command, _score = trigger_match
                emit(
                    "trigger",
                    text=recognized_text,
                    command=command,
                    kind=kind,
                    source="final",
                    level_rms_percent=decision_level_percent,
                    **diagnostics,
                )
                last_trigger_at = now
                recognizer.Reset()
                recent_levels.clear()
            elif trigger_match:
                reasons = []
                if not level_ok:
                    reasons.append("volume too low")
                if not confidence_ok:
                    reasons.append("acoustic confidence too low")
                emit(
                    "transcript",
                    text=recognized_text,
                    final=True,
                    level_rms_percent=decision_level_percent,
                    blocked_reason=" and ".join(reasons),
                    **diagnostics,
                )
            else:
                emit(
                    "transcript",
                    text=recognized_text,
                    final=True,
                    level_rms_percent=decision_level_percent,
                    blocked_reason=("spoken sleep off during playback"
                                    if ignored_sleep_during_playback else ""),
                    **diagnostics,
                )
        recent_levels.clear()
        utterance_peak_level = 0.0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"[Vosk] Command detector error: {exc}", file=sys.stderr, flush=True)
        raise
