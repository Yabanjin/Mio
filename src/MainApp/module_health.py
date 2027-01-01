"""Which modules work right now.

Mio never stops because one of them is missing: she goes on without it, the chat says which one and what to do, and
the module is used again by itself as soon as it answers. The notices are only displayed, never remembered.
"""
import logging
import threading
import time

import requests

PERIOD = 5          # seconds between two checks
FAILURES = 3        # failed checks in a row before a running module is put aside
STARTUP_WAIT = 60   # seconds given to the modules to load; the late ones join later

# What the chat says. {0}: the technical reason.
HELP = {
    'voice_input': 'Mio cannot listen: microphone or voice commands not available ({0}). Write to her, or check Customize › Voice capture, then click Save + Reload.',
    'transcription': 'Mio cannot understand your voice: the transcription does not answer ({0}). Write to her, or check Customize › Advanced › Graphics cards.',
    'speech_output': 'Mio has no voice: the voice service does not answer ({0}). She replies in writing. Check Customize › Mio’s voice or › Advanced › Graphics cards.',
    'voice_changer': 'The voice changer does not work ({0}). Mio speaks with the basic voice. Check Customize › Mio’s voice.',
    'face_recognition': 'The camera or the face recognition does not answer ({0}). Mio goes on without checking faces. Check Customize › Face recognition.',
    'vector_memory': 'The memory does not answer ({0}). Mio goes on without her long-term memories.',
}
BACK = {
    'voice_input': 'Mio listens again.', 'transcription': 'Mio understands your voice again.', 'speech_output': 'Mio has her voice back.',
    'voice_changer': 'The voice changer works again.', 'face_recognition': 'The camera works again.', 'vector_memory': 'The memory works again.',
}


def plain(error):
    """The reason in a few words."""
    if isinstance(error, requests.Timeout):
        return 'no answer'
    if isinstance(error, requests.ConnectionError) or 'Max retries exceeded' in str(error):
        return 'it is not running'
    return (str(error) or type(error).__name__).splitlines()[0][:160]


class ModuleHealth:
    """``modules`` is the live dictionary of switches: a switch of the same name as a check follows its state.
    ``checks``: {name: function that raises when the module does not work}. ``notice(key, text)`` shows a text."""

    def __init__(self, modules, checks, notice):
        self.modules, self.checks, self.notice = modules, checks, notice
        self.failures = dict.fromkeys(checks, 0)
        self.down = set()

    def failing(self):
        """One check of every module: {name: reason} of those that do not work."""
        result = {}
        for name, check in self.checks.items():
            try:
                check()
            except Exception as error:  # whatever the reason, the others go on
                result[name] = plain(error)
        return result

    def tell(self, name, text):
        if name != 'voice_changer' or 'speech_output' not in self.down:  # same service: said once
            self.notice('module-' + name, text)

    def put_aside(self, name, reason):
        if name in self.down:
            return
        self.down.add(name)
        if name in self.modules:
            self.modules[name] = False
        logging.warning('Module put aside: %s (%s)', name, reason)
        self.tell(name, HELP[name].replace('{0}', reason))

    def bring_back(self, name):
        self.down.discard(name)
        if name in self.modules:
            self.modules[name] = True
        logging.info('Module back: %s', name)
        self.tell(name, BACK[name])

    def wait_for_startup(self, stopped, wait=STARTUP_WAIT):
        """Until everything answers, or the wait is over: Mio then starts without the missing modules."""
        deadline = time.monotonic() + wait
        while not stopped.is_set():
            failing = self.failing()
            if not failing or time.monotonic() >= deadline:
                for name, reason in failing.items():
                    self.put_aside(name, reason)
                return
            stopped.wait(1)

    def check_once(self):
        failing = self.failing()
        for name in self.checks:
            if name not in failing:
                self.failures[name] = 0
                if name in self.down:
                    self.bring_back(name)
                continue
            self.failures[name] += 1
            if self.failures[name] >= FAILURES:
                self.put_aside(name, failing[name])

    def watch(self, stopped):
        while not stopped.wait(PERIOD):
            self.check_once()

    def start(self, stopped):
        threading.Thread(target=self.watch, args=(stopped,), daemon=True, name='Mio-Modules').start()
