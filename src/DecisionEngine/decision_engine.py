"""Is this sentence for Mio? Asked once per finished sentence, before the language model is called.

The Arbiter (a small trained encoder, not shipped: its model is given by "model") reads the last turns with the name of
each voice, Mio's own lines included, and fills a sheet: recipient, urge, category, language. It never speaks or acts.

settings/components/decision.json, "mode":
  off      nothing runs: Mio answers every recognised voice
  observe  the decision is only written in the log; Mio still answers every recognised voice
  active   Mio answers only what is meant for her; the rest stays in the chat, without a call to the language model
"tender_words": words of love. They are for a person, never for Mio, so the code decides and not the model.
"gpu_uuid": graphics card of the Arbiter, empty = processor. It falls back to the processor when the card is missing.
Whatever fails (no trained model, process stopped, late answer), Mio answers as in "off": she never blocks.
Turns live in memory only. An unknown voice is context for the Arbiter: never shown, remembered or sent elsewhere.
"""
import json
import logging
import math
import queue
import re
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / 'settings/components/decision.json'
PEOPLE = ROOT / 'MainApp/config/contexte_reconnaissance.json'  # person cards of the interface
IDENTITY = ROOT / 'settings/components/identity.json'
PYTHON = ROOT / 'Arbitre/env/Scripts/python.exe'
SCRIPT = Path(__file__).resolve().parent / 'arbiter_process.py'
MODES = ('off', 'observe', 'active')
TENDER_WORDS = 12     # a longer sentence may only tell about love: the model reads it
HISTORY_TURNS = 8      # what the model was trained with
TURN_CHARACTERS = 400  # people answer the end of a long reply, so the end is kept
FOR_MIO = ('question_for_mio', 'follow_up_mio')  # categories that can only be for her
WHO = {'mio': 'Mio', 'other': 'somebody else', 'nobody': 'nobody'}
READABLE, RECORDS = logging.getLogger('mio.arbiter.text'), logging.getLogger('mio.arbiter.records')
FAILURES = 3           # late or missing answers in a row before the Arbiter is left alone until the restart


def validate(value):
    if not isinstance(value, dict) or value.get('mode') not in MODES:
        raise ValueError('decision.json, mode: off, observe or active.')
    if not isinstance(value.get('model'), str):
        raise ValueError('decision.json, model: folder of the trained model, or empty.')
    timeout = value.get('timeout_seconds')
    if type(timeout) not in (int, float) or not 0 < timeout <= 10:
        raise ValueError('decision.json, timeout_seconds: above 0, 10 at most.')
    if not isinstance(value.get('gpu_uuid', ''), str):
        raise ValueError('decision.json, gpu_uuid: identifier of the graphics card, or empty for the processor.')
    words = value.get('tender_words', [])
    if not isinstance(words, list) or any(not isinstance(word, str) or not word.strip() for word in words):
        raise ValueError('decision.json, tender_words: list of words.')
    threshold = value.get('speak_threshold')
    if threshold is not None and (type(threshold) not in (int, float) or not math.isfinite(threshold) or not 0 <= threshold <= 1):
        raise ValueError('decision.json, speak_threshold: null, or a number from 0 to 1.')
    return value


def people_of_the_interface():
    """Names the user wrote in the interface (person cards and their own name): said in a sentence, they are people, not Mio."""
    try:
        cards = json.loads(PEOPLE.read_text(encoding='utf-8-sig'))
        names = [*cards['aliases'].values(), json.loads(IDENTITY.read_text(encoding='utf-8-sig'))['user_name']]
        hidden = {name.casefold() for name in (*cards['ignored_names'], *cards['self_voice_names'])}
        return [name for name in dict.fromkeys(names) if name.casefold() not in hidden]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        logging.warning('Arbiter: names of the interface unreadable; it decides without them.', exc_info=True)
        return []


def shortened(text):
    text = ' '.join(str(text).split())
    return text if len(text) <= TURN_CHARACTERS else '… ' + text[-TURN_CHARACTERS:].split(' ', 1)[-1]


class DecisionEngine:
    def __init__(self, config, *, forget_seconds=600, command=None, clock=time.monotonic, journal=None, people=()):
        self.config = validate(config)
        self.forget_seconds, self.clock = forget_seconds, clock
        self.command = command or [str(PYTHON), '-u', '-B', str(SCRIPT), str(ROOT / self.config['model']), self.config.get('gpu_uuid', '')]
        self.turns = deque(maxlen=HISTORY_TURNS)
        self.people = list(people)  # names of the interface
        words = '|'.join(re.escape(word.casefold()) for word in sorted(self.config.get('tender_words', []), key=len, reverse=True))
        self.tender = re.compile(rf'(?<![a-zà-ÿœ])(?:{words})(?![a-zà-ÿœ])') if words else None
        self.journal = journal  # folder of the readable journal, or None
        self.waiting = self.judged = None  # sentence whose answer is awaited; last one judged (for the journal only)
        self.answers = queue.Queue()
        self.lock = threading.Lock()
        self.wanted, self.can_help, self.urgent = True, False, False
        self.process, self.ready, self.failures, self.number = None, False, 0, 0

    @property
    def enabled(self):
        return self.config['mode'] != 'off'

    def start(self):
        """Loads the model in the background; until it is ready Mio answers as usual."""
        if not self.enabled or self.process is not None:
            return
        if not self.config['model'] or not (ROOT / self.config['model'] / 'arbiter.pt').is_file():
            logging.warning('Arbiter: no trained model; Mio answers every recognised voice.')
            return
        try:
            self.process = subprocess.Popen(self.command, cwd=str(ROOT), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL, text=True, encoding='utf-8', bufsize=1,
                                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except OSError:
            logging.exception('Arbiter unavailable; Mio answers every recognised voice.')
            return
        threading.Thread(target=self._listen, args=(self.process,), daemon=True, name='Mio-Arbiter').start()

    def _listen(self, process):
        for line in process.stdout:
            try:
                message = json.loads(line)
            except ValueError:
                continue  # a library wrote on the pipe
            if message.get('ready'):
                self.ready = True
                logging.info('Arbiter ready in %s s on %s (mode %s).', message.get('seconds'), message.get('device', '?'), self.config['mode'])
            elif 'id' in message:
                self.answers.put(message)
        if self.ready or process.poll():
            logging.warning('Arbiter stopped; Mio answers every recognised voice.')
        self.ready = False

    def heard(self, speaker, text, *, authorized):
        """A sentence of the room; speaker None = unknown voice."""
        if self.enabled and str(text).strip():
            with self.lock:
                self.turns.append((self.clock(), {'speaker': speaker, 'authorized': bool(authorized and speaker), 'text': shortened(text)}))

    def mio_said(self, text):
        self.heard('Mio', text, authorized=False)
        with self.lock:
            sentence, self.waiting = self.waiting, None
            if sentence is None:
                self.judged = None  # typed message or line of her own: not the answer to a judged sentence
        self._write_answer(sentence, 'Mio answered', text)

    def ended(self, partial=''):
        """The turn is over; what was already written when no complete answer came."""
        with self.lock:
            sentence, self.waiting = self.waiting, None
        self._write_answer(sentence, *(('Mio cut before the end', partial) if partial else ('Mio did not answer', '(Stop, failure or nothing to say)')))

    def stopped(self):
        """Stop command: perhaps an answer nobody wanted."""
        with self.lock:
            sentence, self.judged = self.judged, None
        self._write_answer(sentence, 'STOP asked', '')

    def _write_answer(self, sentence, event, text):
        if self.journal is None or sentence is None or not READABLE.handlers:
            return
        now, text = time.strftime('%Y-%m-%d %H:%M:%S'), ' '.join(str(text).split())
        READABLE.info('%s  << %s%s\n     (after “%s”)\n', now, event, ' : ' + text if text else '', sentence)
        RECORDS.info(json.dumps({'time': now, 'event': event, 'text': text, 'sentence': sentence}, ensure_ascii=False))

    def forget(self):
        with self.lock:
            self.turns.clear()

    def judge(self, *, situation='', mio_speaking=False):
        """Sheet for the last turn heard, or None when the Arbiter cannot tell."""
        if not self.ready or self.failures >= FAILURES:
            return None
        with self.lock:
            turns = [turn for when, turn in self.turns if self.clock() - when <= self.forget_seconds]
            self.number += 1
            number = self.number
        if not turns or turns[-1]['speaker'] == 'Mio':
            return None
        try:
            self.process.stdin.write(json.dumps({'id': number, 'turns': turns, 'situation': situation, 'people': self.people,
                                                 'mio_speaking': bool(mio_speaking)}, ensure_ascii=False) + '\n')
            self.process.stdin.flush()
            deadline = time.monotonic() + self.config['timeout_seconds']
            while True:
                answer = self.answers.get(timeout=max(0.001, deadline - time.monotonic()))
                if answer['id'] == number:  # an older answer came too late: skipped
                    break
            if 'sheet' not in answer:
                raise ValueError(answer.get('error', 'no sheet'))
        except (OSError, ValueError, queue.Empty) as error:
            self.failures += 1
            logging.warning('Arbiter without an answer (%s, %s/%s); Mio answers.', type(error).__name__, self.failures, FAILURES)
            return None
        self.failures = 0
        sheet = answer['sheet']
        if sheet['category'] in FOR_MIO and sheet['recipient'] != 'mio':
            # The two answers contradict each other: Mio answers. "confidence" is still that of the first recipient.
            sheet = dict(sheet, recipient='mio', corrected_from=sheet['recipient'])
        last = turns[-1]['text'].casefold().replace('’', "'")
        if self.tender and sheet['recipient'] == 'mio' and self.tender.search(last) and not re.search('mio|ミオ', last) and len(last.split()) <= TENDER_WORDS:
            sheet = dict(sheet, recipient='nobody', corrected_from='mio')
        return sheet

    def mio_answers(self, *, situation='', priority=False):
        """Called for a sentence already accepted as a recognised voice: True when Mio must answer it.
        priority: Mio opens the dialogue whatever the Arbiter thinks; its own opinion stays in self.wanted,
        and self.can_help tells that people talk to each other and Mio has something useful to add (self.urgent: at once)."""
        self.wanted, self.can_help, self.urgent = True, False, False
        self.silence = ''  # why Mio says nothing, shown beside the sentence
        if not self.enabled:
            return True
        with self.lock:
            turns = [turn for _when, turn in self.turns]
        sheet = self.judge(situation=situation)
        if sheet is None:
            self._write(turns, situation, None, True, True)
            return True
        threshold = self.config['speak_threshold']
        wanted = sheet['recipient'] == 'mio' and (threshold is None or sheet['urge'] >= threshold)
        with self.lock:
            last = self.turns[-1][1] if self.turns else {'speaker': None, 'text': ''}
        logging.info('Arbiter (%s): %s | for %s %.0f %%, %s, urge %.2f, language %s, %s ms | %s: %s', self.config['mode'],
                     'answer' if wanted else 'stay silent', sheet['recipient'], 100 * sheet['confidence'], sheet['category'],
                     sheet['urge'], sheet['language'], sheet['ms'], last['speaker'] or 'UNKNOWN', last['text'])
        self.wanted, self.can_help = wanted, sheet['recipient'] == 'other'
        self.urgent = self.can_help and sheet['category'] == 'urgent'
        answered = wanted or priority or self.config['mode'] == 'observe'
        self.silence = '' if answered else sheet['category'] if sheet['recipient'] != 'mio' else 'not_now'
        self._write(turns, situation, sheet, wanted, answered, priority)
        return answered

    def _write(self, turns, situation, sheet, wanted, answered, priority=False):
        """One decision in arbiter.txt (to read) and arbiter.jsonl (to measure); a full disk never stops Mio."""
        if self.journal is None or not turns:
            return
        with self.lock:
            self.judged = turns[-1]['text']
            self.waiting = self.judged if answered else None
        try:
            if not READABLE.handlers:
                from log_policy import handler
                for logger, name in ((READABLE, 'arbiter.txt'), (RECORDS, 'arbiter.jsonl')):
                    output = handler(Path(self.journal) / name)
                    output.setFormatter(logging.Formatter('%(message)s'))
                    logger.addHandler(output)
                    logger.setLevel(logging.INFO)
                    logger.propagate = False
            now = time.strftime('%Y-%m-%d %H:%M:%S')
            if sheet is None:
                head = 'NO OPINION  (Arbiter not ready, failed or late: Mio answers)'
            else:
                head = (('ANSWER' if wanted else 'STAY SILENT') + f"  for {WHO.get(sheet['recipient'], sheet['recipient'])}, sure at {100 * sheet['confidence']:.0f} %"
                        f" | {sheet['category']} | urge {sheet['urge']:.2f} | {sheet['ms']} ms")
                if sheet.get('corrected_from'):
                    head = head.replace(', sure at', f", corrected (it had said: {WHO.get(sheet['corrected_from'], sheet['corrected_from'])}, sure at", 1).replace(' %', ' %)', 1)
                if answered and not wanted:
                    head += ' | (priority mode: Mio opens the dialogue)' if priority else ' | (observation: Mio answered anyway)'
            lines = [f"     {turn['speaker'] or 'UNKNOWN'}: {turn['text']}" for turn in turns[-4:-1]]
            READABLE.info('%s  %s\n%s  >> %s : %s\n', now, head, ''.join(line + '\n' for line in lines),
                          turns[-1]['speaker'] or 'UNKNOWN', turns[-1]['text'])
            RECORDS.info(json.dumps({'time': now, 'mode': self.config['mode'], 'wanted': wanted, 'answered': answered,
                                     'sheet': sheet, 'situation': situation, 'turns': turns}, ensure_ascii=False))
        except (OSError, ValueError, KeyError, ImportError):
            logging.warning('Journal of the Arbiter not written.', exc_info=True)

    def close(self):
        self.ready = False
        if self.process is not None and self.process.poll() is None:
            try:
                self.process.stdin.close()  # it ends by itself
                self.process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                self.process.kill()


def load(**options):
    """Engine of the saved settings; damaged settings leave it off."""
    options.setdefault('journal', ROOT / 'logs/details')
    options.setdefault('people', people_of_the_interface())
    try:
        return DecisionEngine(json.loads(CONFIG.read_text(encoding='utf-8-sig')), **options)
    except (OSError, ValueError) as error:
        logging.warning('Arbiter off: %s', error)
        return DecisionEngine({'mode': 'off', 'model': '', 'timeout_seconds': 1, 'speak_threshold': None}, **options)
