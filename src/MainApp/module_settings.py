"""Feature choices shared by the engine and the settings."""
import json
from pathlib import Path

DEFAULTS = dict(local_llm_enabled=True, voice_input=True, speaker_recognition=True, face_recognition=True,
                speech_output=True, voice_changer=True, vector_memory=True)


def validate_modules(value):
    if not isinstance(value, dict) or set(value) != set(DEFAULTS):
        raise ValueError('Module settings must contain the supported feature switches')
    if any(type(v) is not bool for v in value.values()):
        raise ValueError('Module switches must be on or off')


def load_modules(root):
    path = Path(root) / 'settings/modules.json'
    value = json.loads(path.read_text(encoding='utf-8-sig')) if path.is_file() else dict(DEFAULTS)
    value.setdefault("local_llm_enabled", True)
    validate_modules(value)
    # Only a recognized voice can talk to Mio: speaker recognition always goes with the microphone.
    value['speaker_recognition'] = value['voice_input']
    if value['vector_memory']:
        memory_path = Path(root) / 'MainApp/config/memoire_vectorielle.json'
        memory = json.loads(memory_path.read_text(encoding='utf-8-sig'))
        selected = value['local_llm_enabled'] and memory.get('local_memory_enabled', True)
        for provider in ('gpt', 'gemini'):
            if memory.get(provider + '_memory_enabled', False):
                config = json.loads((Path(root) / 'settings/online' / (provider + '.json')).read_text(encoding='utf-8-sig'))
                selected = selected or config.get('enabled', False)
        value['vector_memory'] = bool(memory.get('enabled', True) and selected)
    return value


def needs_component(modules, name):
    if name == 'llm':
        return modules['local_llm_enabled']
    if name in ('transcription', 'microphone_utility'):
        return modules['voice_input']
    if name in ('camera', 'face_recognition'):
        return modules['face_recognition']
    if name in ('french_voice', 'multilingual_voice'):
        from voice_routing import load, uses
        # The voice service also holds the voice changer, used with an external voice too.
        return modules['speech_output'] and (modules['voice_changer'] or uses(load(Path(__file__).resolve().parent.parent), 'melo'))
    if name == 'voice_changer':
        return modules['speech_output'] and modules['voice_changer']
    if name == 'vector_memory':
        return modules['vector_memory']
    return True


class NoSpeakerRecognition:
    process = None

    def identify(self, audio):
        return {'speakers': []}

    def warm_up(self):
        pass

    def close(self):
        pass
