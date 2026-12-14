"""Voice slot of each assistant and a playback completion signal. No model/UI."""
import json
from pathlib import Path
import threading
from cancellable_work import TurnCancelled

VOICES = Path(__file__).resolve().parents[1] / 'settings/online/rvc_voices.json'


def slot(provider):
    """Read at each sentence: a voice chosen in Settings is heard at once."""
    value = json.loads(VOICES.read_text(encoding='utf-8-sig')).get(provider)
    if type(value) is not int or value < 0:
        raise ValueError('Missing RVC voice slot for ' + str(provider))
    return value


class SpeechCompletion:
    def __init__(self):
        self.event = threading.Event()
        self.success = False

    def finish(self, success):
        if not self.event.is_set():
            self.success = success
            self.event.set()

    def wait(self, current):
        while not self.event.wait(.025):
            if not current():
                raise TurnCancelled()
        if not current():
            raise TurnCancelled()
        return self.success


def finish(timing, success):
    completion = (timing or {}).get('speech_completion')
    if completion is not None:
        completion.finish(success)
