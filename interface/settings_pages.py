"""Settings pages and editable projections of existing files; no duplicate settings."""
import json
from pathlib import Path

LEGACY_SECTIONS = ('Mio — Main settings', 'Mio — Modules', 'Microphone', 'Online — Commands', 'Online — GPT', 'Online — Gemini', 'Mio — Texts', 'Mio — Timings',
            'Language model', 'Whisper transcription', 'Piper voice', 'Melo voices',
            'Voice changer', 'Agent DVR camera', 'CodeProject.AI faces',
            'SpeechBrain recognition', 'Vosk keywords', 'Silero VAD', 'WebRTC echo cancellation',
            'Vector memory', 'MicroBoost', 'Startup')
SECTIONS = ('General', 'Chat', 'LLM', 'Microphone', 'Whisper transcription',
            'Vosk keywords', 'SpeechBrain recognition', 'Silero VAD',
            'WebRTC echo cancellation', 'TTS speech output', 'Piper voice', 'Melo voices',
            'Voice changer', 'Agent DVR camera', 'CodeProject.AI faces', 'Vector memory', 'Startup')
VIEWS = {}

def legacy_catalog(root, section, application):
    source_root = root / 'src'
    main = source_root / 'MainApp'
    entries = []
    def file(label, relative):
        path = (root if relative.startswith('settings/') else source_root) / relative
        if path.is_file():
            entries.append((label, path))
    def view(label, slug, sources):
        path = root / 'settings/.views' / (slug + '.json')
        VIEWS[path.resolve()] = [(label, (root if source.startswith('settings/') else source_root) / source, predicate) for label, source, predicate in sources]
        entries.append((label, path))
    def launch(name):
        index = {'llm': 0, 'camera': 1, 'face_recognition': 2, 'voice_changer': 3}.get(name)
        if index is not None:
            view('Program launch', 'launch-' + name,
                 [('Program', 'settings/interface.json', ('external_services', index))])
    def configs(folder):
        base = source_root / folder
        for path in sorted(base.glob('*.json')) + sorted((base / 'config').glob('*.json')):
            if any(word in path.name.lower() for word in ('ready', 'status', 'cache')):
                continue
            entries.append((path.stem.replace('_', ' ').capitalize(), path))
    timing = lambda key: key.endswith(('_seconds', '_ms')) or key == 'face_context_confirm_seconds'
    def microphone():
        view('Microphone connection and level', 'microphone-setup', [
            ('Audio', 'MainApp/config/peripheriques_audio.json', lambda k: True),
            ('MicroBoost', 'settings/interface.json', ('startup_tools', 0))])
    if section == LEGACY_SECTIONS[0]:
        file('Chat appearance', 'MainApp/config/interface_chat.json')
        microphone()
        file('Audio output and recognition', 'MainApp/config/connexion.json')
        file('Pronunciation', 'MainApp/config/prononciation.json')
        view('Language controls', 'language-controls', [('Languages', 'MainApp/config/langues_reponse.json', lambda k: k in ('temperature', 'min_detection_letters', 'min_rejection_confidence', 'short_detection_letters'))])
        view('Clock enabled', 'clock-enabled', [('Clock', 'MainApp/config/horloge.json', lambda k: k != 'instruction')])
        view('Detection and buffers', 'main-runtime', [('Runtime', 'MainApp/config/fonctionnement.json', lambda k: not timing(k))])
        view('Mode selection', 'main-modes', [('Modes', 'MainApp/config/conditions_prompt.json', lambda k: not timing(k))])
    elif section == 'Microphone':
        microphone()
    elif section == 'Mio — Modules':
        file('Enabled modules', 'settings/modules.json')
    elif section.startswith('Online —'):
        provider = {'Online — Commands': 'routing', 'Online — GPT': 'gpt', 'Online — Gemini': 'gemini'}[section]
        file('Provider settings', 'settings/online/' + provider + '.json')
    elif section == 'Mio — Texts':
        for path in sorted((main / 'prompt').glob('*.txt')):
            entries.append(('Prompt / ' + path.stem, path))
        for path in sorted((main / 'reponse_auto').rglob('*.json')):
            entries.append(('Automatic reply / ' + path.parent.name, path))
        view('Response language text', 'language-text', [('Languages', 'MainApp/config/langues_reponse.json', lambda k: k not in ('temperature', 'min_detection_letters', 'min_rejection_confidence', 'short_detection_letters'))])
        view('Clock wording', 'clock-text', [('Clock', 'MainApp/config/horloge.json', lambda k: k == 'instruction')])
        view('Recognition wording', 'main-recognition', [('Context', 'MainApp/config/contexte_reconnaissance.json', lambda k: not timing(k))])
        file('Japanese units', 'MainApp/config/unites_japonaises.json')
    elif section == 'Mio — Timings':
        view('Mio timing settings', 'main-timings', [(name, 'MainApp/config/' + name + '.json', timing)
             for name in ('fonctionnement', 'conditions_prompt', 'contexte_reconnaissance')])
    elif section == 'Startup':
        entries.append(('Interface runtime', application))

    elif section == 'Language model':
        file('Connection and model', 'settings/components/llm.json')
        file('Generation', 'MainApp/config/llm_generation.json')
        file('Local model loading', 'LM Studio/mio-load.json')
        launch('llm')
    elif section in ('Whisper transcription', 'Piper voice', 'Melo voices'):
        folder, component = {'Whisper transcription': ('Whisper Turbo', 'transcription'),
            'Piper voice': ('PiperTTS', 'french_voice'), 'Melo voices': ('MeloTTS', 'multilingual_voice')}[section]
        file('Connection', f'settings/components/{component}.json')
        configs(folder)
        launch(component)
    elif section in ('Agent DVR camera', 'CodeProject.AI faces'):
        camera = section == 'Agent DVR camera'
        key = 'snapshot_url' if camera else 'recognition_url'
        view('Connection', 'camera' if camera else 'face', [('Endpoint', 'settings/components/camera.json', lambda k: k == key)])
        launch('camera' if camera else 'face_recognition')
    elif section == 'Voice changer':
        file('Connection', 'settings/components/voice_changer.json')
        launch('voice_changer')
    elif section == 'MicroBoost':
        view('Microphone utility', 'microphone-utility',
             [('Program', 'settings/interface.json', ('startup_tools', 0))])
    elif section == 'Vector memory':
        file('Mio memory client', 'MainApp/config/memoire_vectorielle.json')
        configs('MemoireVectorielle')
        file('Extraction instructions', 'MemoireVectorielle/extraction_prompt.txt')
        launch('vector_memory')
    else:
        folder = {'SpeechBrain recognition': 'Speechbrain', 'Vosk keywords': 'VoskServer',
                  'Silero VAD': 'SileroVAD', 'WebRTC echo cancellation': 'WebRTC'}[section]
        configs(folder)
        if folder == 'VoskServer':
            for path in sorted((main / 'trigger').rglob('*.txt')):
                entries.append(('Command / ' + str(path.relative_to(main / 'trigger')), path))
    return entries

def catalog(root, section, application):
    # Keep old entry points compatible while presenting module-owned settings.
    section = {'Mio — Main settings': 'General', 'Mio — Modules': 'General', 'Modules': 'General',
               'Language model': 'LLM'}.get(section, section)
    source_root = root / 'src'
    entries = []
    def add(label, relative):
        path = (root if relative.startswith('settings/') else source_root) / relative
        if path.is_file():
            entries.append((label, path))
    def projection(label, slug, source, predicate):
        source_path = (root if source.startswith('settings/') else source_root) / source
        data = json.loads(source_path.read_text(encoding='utf-8-sig'))
        if not any(predicate(key) for key in data):
            return
        path = root / 'settings/.views' / (slug + '.json')
        VIEWS[path.resolve()] = [(label, source_path, predicate)]
        entries.append((label, path))
    if section == 'General':
        add('Local enabled and modules', 'settings/modules.json')
        for provider in ('gpt', 'gemini'):
            projection(provider.upper() + ' enabled', 'enabled-' + provider,
                       'settings/online/' + provider + '.json', lambda k: k == 'enabled')
    elif section == 'Chat':
        add('Chat appearance', 'MainApp/config/interface_chat.json')
        for path in sorted((source_root / 'MainApp/reponse_auto').rglob('*.json')):
            entries.append(('Automatic reply / ' + path.parent.name, path))
    elif section == 'LLM':
        for old, prefix in [('Language model', 'Local'), ('Online — GPT', 'GPT'),
                            ('Online — Gemini', 'Gemini'), ('Online — Commands', 'Switch commands')]:
            entries.extend((prefix + ' / ' + label, path) for label, path in legacy_catalog(root, old, application))
        for path in sorted((source_root / 'MainApp/prompt').glob('*.txt')):
            entries.append(('Prompt / ' + path.stem, path))
        add('Response languages and instructions', 'MainApp/config/langues_reponse.json')
        add('Date and time context', 'MainApp/config/horloge.json')
        add('Local family modes', 'MainApp/config/conditions_prompt.json')
        add('Japanese units', 'MainApp/config/unites_japonaises.json')
    elif section == 'TTS speech output':
        add('Audio output and recognition connections', 'MainApp/config/connexion.json')
        add('Pronunciation', 'MainApp/config/prononciation.json')
    else:
        entries.extend(legacy_catalog(root, section, application))
        if section == 'Microphone':
            entries.extend(('MicroBoost / ' + label, path) for label, path in legacy_catalog(root, 'MicroBoost', application))
    def owner(key):
        if key.startswith(('face_', 'unknown_face_')): return 'CodeProject.AI faces'
        if key.startswith('memory_'): return 'Vector memory'
        if key.startswith('rvc_'): return 'Voice changer'
        if key.startswith('tts_'): return 'TTS speech output'
        if key.startswith('speaker_'): return 'SpeechBrain recognition'
        if key.startswith(('whisper_', 'stt_', 'progressive_')): return 'Whisper transcription'
        if key.startswith('phrase_vad_'): return 'Silero VAD'
        if key == 'startup_timeout_seconds': return 'Startup'
        return 'Microphone'
    projection('Runtime thresholds and timing', 'runtime-' + section.replace(' ', '-'),
               'MainApp/config/fonctionnement.json', lambda k: owner(k) == section)
    if section in ('CodeProject.AI faces', 'SpeechBrain recognition'):
        add('Recognition context', 'MainApp/config/contexte_reconnaissance.json')
    return entries

def projected_read(path, read):
    result = {}
    for label, source, selector in VIEWS[path.resolve()]:
        data = read(source)
        if isinstance(selector, tuple):
            for key in selector:
                data = data[key]
            result[label] = data
        else:
            result[label] = {key: value for key, value in data.items() if selector(key)}
    return result

def projected_write(path, value, read, write):
    for label, source, selector in VIEWS[path.resolve()]:
        data = read(source)
        if isinstance(selector, tuple):
            target = data
            for key in selector[:-1]:
                target = target[key]
            target[selector[-1]] = value[label]
        else:
            allowed = {key for key in data if selector(key)}
            if set(value[label]) != allowed:
                raise ValueError('Keep the existing fields in this settings page.')
            data.update(value[label])
        write(source, data)
