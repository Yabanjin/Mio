"""Record a voice sample for voice recognition, with Mio's own microphone (people cards and Quick setup).

The sample must sound like what Mio hears later: same input, same channel choice (InputMonitor of the microphone page).
Nothing is written before "Keep this recording". Files go to Speechbrain/echantillons/<name>/; older ones stay.
"""
import re
import time
import wave
from pathlib import Path
from tkinter import ttk

from i18n import language, tr
from microphone_settings import CABLE, InputMonitor, LevelMeter, StatusLabel
from reglages_audio import SAMPLE_RATE, dbfs
from settings_store import ROOT, read

AUDIO = ROOT / 'MainApp/config/peripheriques_audio.json'
STARTUP = ROOT / 'settings/components/startup.json'
SAMPLES = ROOT / 'Speechbrain/echantillons'

BLOCK = SAMPLE_RATE // 10   # levels are read ten times per second, not more
LONGEST = 45                # seconds: the recording stops by itself
ENOUGH_VOICE = 8            # seconds of voice asked: two sentences were enough in the tests of 18 Dec 2026

HOW_TO = ('Mio learns this voice from a short recording, about 20 seconds.\n'
          '1. Only this person speaks. No music, no TV.\n'
          '2. Sit at your usual place, with your usual microphone, and speak as you normally do.\n'
          '3. If Mio is awake, put her to sleep first: otherwise she will answer you.\n'
          '4. Click Record, read the sentences below, then click Stop.\n'
          '5. Listen to it. If it is clear, click “Keep this recording”.')
CHANGED_MICROPHONE = 'New microphone? Record the voices again: Mio recognizes them best with the microphone she listens to.'
# Read aloud, so shown in the reader's language; not interface texts.
SENTENCES = {
    'en': ('Hello Mio, it’s me. I’m home, and I have a lot to tell you today.',
           'Could you play some music, please? Something quiet, not too loud.',
           'Tomorrow morning I’m leaving early, so remind me to take my keys and my phone.',
           'That’s funny, I was just thinking about it! Shall we watch a film tonight?'),
    'fr': ('Bonjour Mio, c’est moi. Je viens de rentrer, et j’ai plein de choses à te raconter.',
           'Tu peux mettre un peu de musique, s’il te plaît ? Quelque chose de calme, pas trop fort.',
           'Demain matin je pars tôt, alors rappelle-moi de prendre mes clés et mon téléphone.',
           'C’est drôle, j’y pensais justement ! On regarde un film ce soir ?'),
}


def check_recording(audio, gate):
    """(True, message) when the recording can serve as a reference; (False, what to do) otherwise."""
    import numpy as np
    blocks = audio[:len(audio) // BLOCK * BLOCK].reshape(-1, BLOCK)
    levels = np.sqrt(np.mean(np.square(blocks, dtype=np.float64), axis=1)) if len(blocks) else np.zeros(0)
    voice = float(np.count_nonzero(levels >= max(gate, 1e-6))) * BLOCK / SAMPLE_RATE
    if not len(audio) or float(np.max(np.abs(audio))) < 1e-5:
        return False, 'No sound at all. Check your microphone in Voice capture › Microphone.'
    if np.count_nonzero(np.abs(audio) >= 0.999) > len(audio) * 0.0005:
        return False, 'The sound is saturated. Lower the microphone, or step back a little, then record again.'
    if voice < ENOUGH_VOICE:
        return False, 'Too short or too quiet. Read all the sentences in your normal voice, closer to the microphone.'
    return True, 'Good recording. Listen to it, then keep it.'


def trimmed(audio, gate):
    """Without the silence before the first word and after the last one (a quarter of a second is left)."""
    import numpy as np
    blocks = audio[:len(audio) // BLOCK * BLOCK].reshape(-1, BLOCK)
    loud = np.flatnonzero(np.sqrt(np.mean(np.square(blocks, dtype=np.float64), axis=1)) >= gate)
    margin = SAMPLE_RATE // 4
    return audio[max(0, loud[0] * BLOCK - margin):(loud[-1] + 1) * BLOCK + margin] if len(loud) else audio


def folder_name(name):
    """Windows-safe folder for a person: accents and Japanese are kept."""
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', ' ', name).strip(' .')
    if not safe:
        raise ValueError('Enter the name of this person first.')
    reserved = re.fullmatch(r'(?i)(con|prn|aux|nul|com\d|lpt\d)', safe.split('.')[0].strip())
    return ('_' if reserved else '') + safe[:60].strip(' .')


def save_recording(audio, name, samples=SAMPLES):
    """Write the recording and return its path. An existing file is never replaced."""
    import numpy as np
    folder = Path(samples) / folder_name(name)
    folder.mkdir(parents=True, exist_ok=True)
    stem, number = 'voice_' + time.strftime('%Y%m%d_%H%M%S'), 1
    path = folder / (stem + '.wav')
    while path.exists():
        number += 1
        path = folder / f'{stem}_{number}.wav'
    with wave.open(str(path), 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(SAMPLE_RATE)
        output.writeframes((np.clip(audio, -1, 1) * 32767).astype('<i2').tobytes())
    return path


class VoiceRecorder(ttk.Frame):
    """Explanations, sentences to read, level bar and Record / Listen / Keep. on_keep(path) is called after saving."""

    def __init__(self, parent, person, on_keep, wraplength=500, audio_config=lambda: read(AUDIO)):
        """person(): who speaks. audio_config(): microphone to record, the saved one by default."""
        super().__init__(parent)
        self.audio_config = audio_config
        self.person, self.on_keep = person, on_keep
        self.monitor = self.after_id = self.audio = None
        self.gate = 0.0
        self.paragraph(HOW_TO, wraplength)
        ttk.Label(self, text='Read aloud:', font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(6, 2))
        for sentence in SENTENCES.get(language(), SENTENCES['en']):
            self.paragraph('— ' + sentence, wraplength, foreground='')  # the window's own text color: the most readable
        self.meter = LevelMeter(self)
        self.meter.pack(fill='x', pady=(8, 4))
        row = ttk.Frame(self)
        row.pack(fill='x')
        self.record_button = ttk.Button(row, text='Record', command=self.toggle)
        self.listen_button = ttk.Button(row, text='Listen', command=self.listen, state='disabled')
        self.keep_button = ttk.Button(row, text='Keep this recording', command=self.keep, state='disabled')
        for button in (self.record_button, self.listen_button, self.keep_button):
            button.pack(side='left', padx=(0, 6))
        self.status = StatusLabel(self, text='Ready. Nothing is being recorded.', wraplength=wraplength, justify='left')
        self.status.pack(fill='x', pady=(6, 2))
        self.paragraph(CHANGED_MICROPHONE, wraplength)
        self.bind('<Destroy>', self.destroyed, add='+')

    def paragraph(self, text, wraplength, foreground='#475569'):  # dark on Quick setup; Settings turns it light
        label = ttk.Label(self, text=text, wraplength=wraplength, foreground=foreground, justify='left')
        label.pack(fill='x', pady=1)
        label.bind('<Configure>', lambda event: event.widget.configure(wraplength=max(200, event.width - 8)))

    def say(self, text):
        self.status.configure(text=text)

    def toggle(self):
        if self.monitor is not None:
            self.monitor.stop()  # poll() sees the end and checks the recording
            return
        try:
            folder_name(self.person())
            config = self.audio_config()
            self.gate = float(config['whisper_gate_rms'])
            boost = read(STARTUP)['programs']['microphone_utility'] if (
                config.get('microphone_source') == 'device' and config['microphone_name_prefix'].startswith(CABLE)) else None
        except (OSError, ValueError, KeyError) as error:
            self.say(str(error))
            return
        self.silence_playback()
        self.audio = None
        self.listen_button.configure(state='disabled')
        self.keep_button.configure(state='disabled')
        self.record_button.configure(text=tr('Stop'))
        self.say('Opening the microphone…')
        self.monitor = InputMonitor(config, boost, seconds=LONGEST, keep_audio=True)
        self.poll()

    def poll(self):
        self.after_id = None
        monitor = self.monitor
        if monitor is None:
            return
        sample = monitor.snapshot()
        if sample:
            self.meter.show(dbfs((sample[0] / sample[1]) ** 0.5), dbfs(sample[2]), dbfs(self.gate))
            self.say('Recording… read the sentences, then click Stop.')
        if monitor.finished:
            self.finish(monitor)
            return
        self.after_id = self.after(100, self.poll)

    def finish(self, monitor):
        self.monitor = None
        self.meter.show()
        self.record_button.configure(text=tr('Record again'))
        if monitor.error:
            self.say(tr('Recording failed: ') + monitor.error)
            return
        audio = monitor.recording()
        good, message = check_recording(audio, self.gate)
        self.audio = trimmed(audio, self.gate)
        self.listen_button.configure(state='normal' if len(audio) else 'disabled')
        self.keep_button.configure(state='normal' if good else 'disabled')
        self.say(message)

    def listen(self):
        try:
            import sounddevice as sd
            sd.play(self.audio, SAMPLE_RATE)
        except Exception as error:
            self.say(tr('Unable to play the recording: ') + str(error))

    def keep(self):
        try:
            path = save_recording(self.audio, self.person())
            message = self.on_keep(path)
        except (OSError, ValueError) as error:
            self.say(str(error))
            return
        self.silence_playback()
        self.audio = None
        self.listen_button.configure(state='disabled')
        self.keep_button.configure(state='disabled')
        self.say(message)

    @staticmethod
    def silence_playback():
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass  # nothing was playing

    def close(self):
        if self.after_id is not None:
            self.after_cancel(self.after_id)
            self.after_id = None
        if self.monitor is not None:
            self.monitor.stop()  # its thread releases the microphone
            self.monitor = None
            self.record_button.configure(text=tr('Record'))
            self.say('Ready. Nothing is being recorded.')
        self.silence_playback()

    def destroyed(self, event):
        if event.widget is self:
            if self.after_id is not None:
                self.after_cancel(self.after_id)
                self.after_id = None
            if self.monitor is not None:
                self.monitor.stop()
                self.monitor = None
            self.silence_playback()
