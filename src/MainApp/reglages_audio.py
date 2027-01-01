"""Audio settings: capture validation and microphone selection."""
import math


def number(value, key, low, high=None, integer=False, positive=False):
    item = value[key]
    if type(item) not in (int, float) or not math.isfinite(item) or (integer and type(item) is not int):
        raise ValueError(f'{key}: whole number required.' if integer else f'{key}: number required.')
    if item < low or (positive and item == low) or (high is not None and item > high):
        if positive:
            raise ValueError(f'{key}: enter a number above {low}.' if high is None else f'{key}: enter a number above {low}, {high} at most.')
        raise ValueError(f'{key}: enter a number of {low} or more.' if high is None else f'{key}: enter a number from {low} to {high}.')


def runtime(value):
    # Face recognition rhythm: awake and asleep (light polling, see face_presence.py).
    for key in ('face_poll_seconds', 'face_sleep_poll_seconds'):
        number(value, key, 0.5, 60)
    for key in ('voice_idle_seconds', 'sentence_silence_seconds', 'stt_timeout_seconds', 'microphone_queue_seconds',
                'progressive_step_seconds', 'progressive_backlog_seconds'):
        number(value, key, 0, positive=True)
    for key in ('audio_preroll_seconds', 'post_mio_guard_seconds', 'progressive_overlap_seconds', 'speaker_final_wait_seconds', 'mio_tail_preroll_seconds'):
        number(value, key, 0)
    for key in ('phrase_vad_speech_probability', 'phrase_vad_continue_probability', 'whisper_min_token_confidence',
                'whisper_ja_min_token_confidence', 'whisper_en_min_token_confidence'):
        number(value, key, 0, 1)
    for key in ('phrase_vad_start_frames', 'utterance_queue_size', 'tts_start_sentences'):
        number(value, key, 1, integer=True)
    if 'tts_chunk_chars' in value:  # text sent to the voice engine in one piece (0 = sentence by sentence)
        number(value, 'tts_chunk_chars', 0, 2000, integer=True)
    if 'live_text_seconds' in value:  # text shown while speaking, every so many seconds (0 = off)
        number(value, 'live_text_seconds', 0, 10)
    if value['progressive_backlog_seconds'] < value['progressive_step_seconds'] + value['progressive_overlap_seconds']:
        raise ValueError('The waiting time must cover the length of a transcription step and its overlap.')


def whisper(value):
    for key in ('text_language_confidence', 'no_speech_threshold'):
        number(value, key, 0, 1)
    number(value, 'text_language_min_letters', 0, integer=True)
    number(value, 'temperature', 0, 1)
    number(value, 'port', 1, 65535, integer=True)
    number(value, 'log_prob_threshold', -math.inf, 0)
    if type(value['beam_size']) is not int or value['beam_size'] != 1:
        raise ValueError('The transcription score needs beam_size=1.')
    languages = value['allowed_languages']
    if not isinstance(languages, list) or not languages or any(not isinstance(x, str) or not x.strip() for x in languages):
        raise ValueError('Transcription languages: at least one language code required.')
    policy = value['language_fallback']
    if type(policy['enabled']) is not bool or policy['language'] not in ('interface', *languages):
        raise ValueError('Fallback language: on or off, and “interface” or a language from the allowed list.')
    number(policy, 'alternative_minimum_probability', 0, 1)


def vosk(value):
    for key in ('min_trigger_rms', 'pause_min_trigger_rms', 'playback_interrupt_min_rms', 'min_text_match', 'wake_min_text_match'):
        number(value, key, 0, 1, positive=True)
    for key in ('min_acoustic_confidence_percent', 'answer_min_acoustic_confidence_percent', 'playback_interrupt_min_acoustic_confidence_percent'):
        number(value, key, 0, 100)
    if type(value['exact_command_only']) is not bool:
        raise ValueError('Exact command only: on or off required.')
    # Partial-result triggers no longer exist: every command waits for the final complete Vosk result.


def profiles(value):
    number(value, 'match_threshold', -1, 1)
    names = set()
    for profile in value['profiles']:
        name = profile['name'].strip()
        if not name or name.casefold() in names:
            raise ValueError('Each voice profile needs its own name.')
        names.add(name.casefold())
        if not isinstance(profile['role'], str) or not profile['role'].strip():
            raise ValueError('Voice role: name required (adult, child, woman, assistant or your own).')
        own = profile.get('match_threshold')
        if own is not None and (type(own) not in (int, float) or not -1 <= own <= 1):
            raise ValueError(('Voice threshold of ' + str(name) + ': number from -1 to 1, or empty for the default one.'))
        if type(profile['authorized']) is not bool or not isinstance(profile['reference_files'], list) or any(not isinstance(x, str) or not x.strip() for x in profile['reference_files']):
            raise ValueError('Voice profile: on or off, and a list of sound files required.')


SAMPLE_RATE = 16000
# The only Windows audio interface Mio listens through: it converts every sound card and webcam to 16 kHz.
INPUT_BACKEND = 'MME'


def resolve_input_device(config, audio):
    source = config.get('microphone_source', 'device')
    if source == 'default':
        index = int(audio.default.device[0])
        if index < 0 or audio.query_devices(index)['max_input_channels'] < 1:
            raise ValueError('No default Windows input is available. Choose one in Windows Sound settings.')
        return index
    if source != 'device':
        raise ValueError('Microphone source must be default or device.')
    prefix = config['microphone_name_prefix'].strip()
    backend = config['microphone_hostapi'].strip()
    if not prefix or not backend:
        raise ValueError('Choose a microphone and its audio backend.')
    # MME cuts names at 31 characters: a longer saved name still finds its device.
    matches = [i for i, device in enumerate(audio.query_devices())
               if device['max_input_channels'] > 0
               and (device['name'].startswith(prefix) or (len(device['name']) == 31 and prefix.startswith(device['name'])))
               and audio.query_hostapis(device['hostapi'])['name'] == backend]
    if len(matches) != 1:
        raise ValueError(f'Input not found or ambiguous: {prefix!r} ({backend}); '
                         f'{len(matches)} matches. Refresh devices and select a unique input.')
    return matches[0]


def input_channels(index, audio):
    """Two channels when the input offers them, so a microphone wired to one side keeps its full level."""
    if audio.query_devices(index)['max_input_channels'] < 2:
        return 1
    try:
        audio.check_input_settings(device=index, channels=2, dtype='float32', samplerate=SAMPLE_RATE)
    except Exception:
        return 1  # the driver mixes the channels itself, as before
    return 2


class ChannelMixer:
    """One mono signal from a mono or stereo input.

    A microphone connected to one side leaves the other channel empty: averaging both would halve the voice.
    The empty channel is then ignored; when both carry the voice they are averaged. The choice is made on
    audible sound only and needs a steady difference, so it does not jump during a sentence.
    """
    AUDIBLE = 0.003      # RMS below which a block says nothing about the wiring
    EMPTY = 4.0          # one side at least 12 dB above the other: the weaker one is empty
    BALANCED = 2.0       # less than 6 dB apart: both sides carry the voice
    DECISION_SECONDS = 0.2

    def __init__(self, sample_rate=SAMPLE_RATE):
        self.needed = self.DECISION_SECONDS * sample_rate
        self.choice = None  # None: average; 0: left; 1: right
        self.weights = (0.5, 0.5)
        self.candidate, self.heard = None, 0

    def decide(self, block):
        import numpy as np
        left, right = np.sqrt(np.mean(np.square(block, dtype=np.float64), axis=0))
        strong, weak = max(left, right), min(left, right)
        if strong < self.AUDIBLE:
            return
        if strong >= self.EMPTY * weak:
            wanted = 0 if left > right else 1
        elif strong < self.BALANCED * weak:
            wanted = None
        else:
            wanted = self.choice  # in between: keep the current choice
        if wanted == self.choice:
            self.heard = 0
            return
        self.heard = self.heard + len(block) if wanted == self.candidate else len(block)
        self.candidate = wanted
        if self.heard >= self.needed:
            self.choice, self.heard = wanted, 0

    def mix(self, block):
        """(samples, channels) -> (samples, 1) float32."""
        import numpy as np
        if block.shape[1] == 1:
            return block.copy()
        self.decide(block)
        target = {None: (0.5, 0.5), 0: (1.0, 0.0), 1: (0.0, 1.0)}[self.choice]
        if target == self.weights:
            gains = np.array(target, dtype=np.float32)
        else:  # progressive change over one block: no click
            gains = np.linspace(self.weights, target, len(block), dtype=np.float32)
            self.weights = target
        return np.sum(block * gains, axis=1, keepdims=True, dtype=np.float32)

    def description(self):
        return {None: 'both channels', 0: 'left channel', 1: 'right channel'}[self.choice]


def dbfs(level):
    return max(-80.0, 20.0 * math.log10(max(float(level), 1e-8)))


def validate_audio(config):
    if config.get('microphone_source', 'device') not in ('device', 'default'):
        raise ValueError('Choose Windows default input or a specific device.')
    if config.get('microphone_source', 'device') == 'device':
        if not config.get('microphone_name_prefix', '').strip() or not config.get('microphone_hostapi', '').strip():
            raise ValueError('Select a specific input device, or use Windows default input.')
        if config['microphone_hostapi'].strip() != INPUT_BACKEND:
            raise ValueError('This microphone entry does not work with Mio. Choose your microphone again in the list.')
    for key in ('vb_cable_gate_rms', 'whisper_gate_rms'):
        value = config[key]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value < 1:
            raise ValueError(f'{key}: expected a finite RMS threshold from 0 (disabled) to less than 1.')
    hold = config['vb_cable_gate_hold_ms']
    if isinstance(hold, bool) or not isinstance(hold, (int, float)) or not math.isfinite(hold) or hold < 0:
        raise ValueError('Gate hold time must be a non-negative number of milliseconds.')
