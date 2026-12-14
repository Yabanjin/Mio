"""Small in-process silence scheduler: no thread, network or model at import."""
import math
import random
import json
from pathlib import Path


def validate(value, voice_idle_seconds=None):
    if not isinstance(value, dict):
        raise ValueError('Initiatives: JSON object required.')
    for key in ('enabled', 'injection_enabled', 'daily_greeting_enabled'):
        if type(value.get(key)) is not bool:
            raise ValueError((str(key) + ': on or off required.'))
    for key in ('wake_delay_seconds', 'idle_min_seconds', 'idle_max_seconds'):
        number = value.get(key)
        if type(number) not in (int, float) or not math.isfinite(number) or number < 1:
            raise ValueError((str(key) + ': delay of 1 second or more required.'))
    if value['idle_max_seconds'] < value['idle_min_seconds']:
        raise ValueError('The longest delay must be at least as long as the shortest one.')
    if voice_idle_seconds is None:
        runtime = Path(__file__).resolve().parent/'config/fonctionnement.json'
        voice_idle_seconds = json.loads(runtime.read_text(encoding='utf-8-sig'))['voice_idle_seconds']
    if value['enabled'] and max(value['wake_delay_seconds'], value['idle_max_seconds']) >= voice_idle_seconds:
        raise ValueError(('The delays of the initiatives must be shorter than the delay before sleep (' + str(voice_idle_seconds) + ' s). Change the delays or turn the initiatives off.'))
    if type(value.get('port')) is not int or not 1024 <= value['port'] <= 65535:
        raise ValueError('Local port: whole number from 1024 to 65535.')
    allocation = Path(__file__).resolve().parent/'config/context_allocations.json'
    memory_limit = json.loads(allocation.read_text(encoding='utf-8-sig'))['local']['reserves']['identity_and_vector_memory']
    if type(value.get('memory_tokens')) is not int or not 1 <= value['memory_tokens'] <= memory_limit:
        raise ValueError(('Injection: 1 to ' + str(memory_limit) + ' tokens, taken from the memory reserve.'))
    prompt = value.get('prompt')
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt.encode('utf-8')) > 700:
        raise ValueError('Initiative instruction: text required, 700 UTF-8 bytes at most.')
    greeting = value.get('daily_greeting_prompt')
    if not isinstance(greeting, str) or not greeting.strip() or len(greeting.encode('utf-8')) > 700:
        raise ValueError('Good morning message: text required, 700 UTF-8 bytes at most.')
    from string import Formatter
    try:
        if any(field != 'name' or spec or conversion for _, field, spec, conversion in Formatter().parse(greeting) if field is not None):
            raise ValueError()
        greeting.format(name='User')
    except (ValueError, KeyError, IndexError) as error:
        raise ValueError('Good morning message: only {name} can be used as a placeholder.') from error
    return value


class Silence:
    def __init__(self, config, uniform=random.uniform):
        self.config = validate(config)
        self.uniform = uniform
        self.deadline = None
        self.pending_idle = False
        self.generation = None
        self.daily_pending = False
        self.daily_dispatched = False

    def wake(self, now, daily=False):
        self.daily_pending = daily and self.config['daily_greeting_enabled'] and self._greeting_day() != self._today()
        self.deadline = now + self.config['wake_delay_seconds']
        self.pending_idle = False

    def user(self):
        self.deadline = None
        self.pending_idle = True

    def stop(self):
        self.daily_pending = False
        self.deadline = None
        self.pending_idle = False

    def due(self, now, *, active, busy, local):
        if not active or not local:
            self.stop()
            return False
        if busy:
            return False
        if self.daily_pending:
            from context_budget import ROOT, atomic_json
            atomic_json(ROOT/'settings/daily-greeting-state.json', {'day': self._today()})
            self.daily_pending = False
            self.daily_dispatched = True
            self.deadline = None
            self.pending_idle = False
            return True
        if not self.config['enabled']:
            self.stop()
            return False
        if self.pending_idle:
            self.deadline = now + self.uniform(self.config['idle_min_seconds'], self.config['idle_max_seconds'])
            self.pending_idle = False
        if self.deadline is None or now < self.deadline:
            return False
        self.deadline = None  # One attempt, then await user input or a new wake.
        return True


    @staticmethod
    def _today():
        from daily_cycle import day_key
        return day_key()

    @staticmethod
    def _greeting_day():
        path = Path(__file__).resolve().parent.parent/'settings/daily-greeting-state.json'
        try:
            return json.loads(path.read_text(encoding='utf-8')).get('day')
        except FileNotFoundError:
            return None

    def prompt(self):
        if self.daily_dispatched:
            from identity_settings import IDENTITY
            self.daily_dispatched = False
            return self.config['daily_greeting_prompt'].format(name=IDENTITY['user_name'])
        return self.config['prompt']
