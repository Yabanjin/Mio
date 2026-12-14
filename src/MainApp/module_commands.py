"""Short, registered actions; never execute model-supplied code or paths."""
import json
import re
import threading

NAME = re.compile(r'[a-z][a-z0-9.]{0,23}\Z')
TAG = re.compile(r'\[\[cmd:([a-z][a-z0-9.]{0,23}):(\{[^\r\n]*?\})\]\]')


class Commands:
    def __init__(self):
        self._entries = {}
        self._lock = threading.RLock()

    def register(self, name, description, validate, execute, *, model_visible=False, authorize=None):
        if not NAME.fullmatch(name) or not callable(validate) or not callable(execute):
            raise ValueError('Command: short name, check and action required.')
        if not isinstance(description, str) or len(description) > 160:
            raise ValueError('Command description: 160 characters at most.')
        if model_visible and not callable(authorize):
            raise ValueError('A command given to the model needs a rule on the user’s request.')
        with self._lock:
            if name in self._entries:
                raise ValueError(('Command already registered: ' + str(name)))
            self._entries[name] = (description, validate, execute, model_visible, authorize)

    def catalogue(self, model_only=False):
        with self._lock:
            return {name: entry[0] for name, entry in self._entries.items()
                    if not model_only or entry[3]}

    def run(self, packet, *, from_model=False, context=None):
        if not isinstance(packet, dict) or set(packet) != {'cmd', 'args'} or not isinstance(packet['args'], dict):
            return {'ok': False, 'error': 'the command is not complete.'}
        with self._lock:
            entry = self._entries.get(packet['cmd']) if isinstance(packet['cmd'], str) else None
        if entry is None or (from_model and not entry[3]):
            return {'ok': False, 'error': 'this command is not available.'}
        try:
            arguments = entry[1](packet['args'])
            if from_model and entry[4](context or {}, arguments) is not True:
                return {'ok': False, 'error': 'you did not ask for this action.'}
            return {'ok': True, 'result': entry[2](arguments)}
        except (ValueError, TypeError, OSError) as error:
            return {'ok': False, 'error': str(error)}

    def extract(self, text):
        """Like avatars: at most one command, no unfinished tag sent to TTS."""
        # Some local models use the short avatar-like form for this read-only action.
        # It still goes through registry validation and user authorization in run().
        def memory_alias(match):
            payload = (match.group(1) or '').strip()
            try:
                if not payload:
                    args = {}
                elif payload.startswith('{'):
                    args = json.loads(payload)
                    if not isinstance(args,dict):
                        raise ValueError('Object required.')
                else:
                    args = {}
                    decoder = json.JSONDecoder()
                    while payload:
                        key = re.match(r'(q|day)\s*(?:=|:)\s*',payload)
                        if not key or key.group(1) in args:
                            raise ValueError('Invalid memory search.')
                        remaining = payload[key.end():]
                        if remaining.startswith('"'):
                            value, end = decoder.raw_decode(remaining)
                            if not isinstance(value, str):
                                raise ValueError('Text required.')
                        else:
                            # Read-only mem also accepts natural unquoted text up to the next named argument.
                            following = re.search(r'(?:,\s*|\s+)(?=(?:q|day)\s*(?:=|:))', remaining)
                            end = following.start() if following else len(remaining)
                            value = remaining[:end].strip()
                            if not value:
                                raise ValueError('Text required.')
                        args[key.group(1)] = value
                        payload = remaining[end:].strip()
                        if payload.startswith(','):
                            payload = payload[1:].strip()
                return '[[cmd:mem:' + json.dumps(args,ensure_ascii=False) + ']]'
            except (ValueError,TypeError):
                return '[[cmd:mem:{"invalid":true}]]'
        text = re.sub(r'\[\[mem(?::([^\r\n]*?))?\]\]', memory_alias, text, flags=re.I)
        packets = []
        def remove(match):
            try:
                arguments = json.loads(match.group(2))
                if isinstance(arguments, dict):
                    packets.append({'cmd': match.group(1), 'args': arguments})
            except ValueError:
                pass
            return ''
        clean = TAG.sub(remove, text)
        unfinished = re.search(r'\[\[(?:cmd:|mem(?=[:\]\s]|$))',clean,re.I)
        if unfinished:
            clean = clean[:unfinished.start()]
        packet = packets[0] if len(packets) == 1 else ({'cmd': '', 'args': {}} if '[[cmd:' in text else None)
        return clean.strip(), packet


COMMANDS = Commands()
