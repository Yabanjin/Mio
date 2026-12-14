"""Feature choices shared by the engine, settings and launchers."""
import json
from pathlib import Path
import sys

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


def bundled_camera(root):
    """True when the camera page still holds the addresses of the programs Mio starts herself (Agent DVR and
    CodeProject.AI). With other addresses, the user runs these programs: Mio only connects to them."""
    root = Path(root)
    own = json.loads((root / 'settings/components/camera.json').read_text(encoding='utf-8-sig'))
    return own == json.loads((root / 'interface/local_connections.json').read_text(encoding='utf-8'))['camera']


def check_camera(root):
    """Address that does not answer, or None."""
    import urllib.error
    import urllib.request
    own = json.loads((Path(root) / 'settings/components/camera.json').read_text(encoding='utf-8-sig'))
    for key in ('snapshot_url', 'recognition_url'):
        try:
            urllib.request.urlopen(own[key], timeout=8).close()
        except urllib.error.HTTPError as error:
            if key == 'snapshot_url' or error.code == 404:
                return own[key]  # the recognition server only accepts pictures: any other refusal means it is there
        except (OSError, ValueError):
            return own[key]
    return None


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


if __name__ == '__main__' and sys.argv[1:] == ['--batch']:
    values = load_modules(Path(__file__).resolve().parent.parent)
    for key, value in values.items():
        print('MIO_FEATURE_' + key.upper() + '=' + str(int(value)))
    from voice_routing import load, uses
    print('MIO_FEATURE_MELO=' + str(int(values['speech_output'] and uses(load(Path(__file__).resolve().parent.parent),'melo'))))
    print('MIO_FEATURE_BUNDLED_CAMERA=' + str(int(bundled_camera(Path(__file__).resolve().parent.parent))))
    print('MIO_FEATURE_READY=1')
if __name__ == '__main__' and sys.argv[1:] == ['--camera']:
    silent = check_camera(Path(__file__).resolve().parent.parent)
    if silent:
        print('[ERREUR] Camera address does not answer: ' + silent)
        sys.exit(1)
