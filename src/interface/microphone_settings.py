"""Input selection and an explicit, temporary raw-input level test."""
import copy
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
from anchored_section_menu import AnchoredSectionMenu
from i18n import tr

from reglages_audio import INPUT_BACKEND, SAMPLE_RATE, ChannelMixer, dbfs, input_channels, resolve_input_device, validate_audio


CABLE = 'CABLE Output'  # VB-CABLE: where MicroBoost sends the louder voice


class StatusLabel(ttk.Label):
    """Messages written while the page is open follow the interface language."""
    def configure(self, **options):
        if 'text' in options:
            options['text'] = tr(options['text'])
        super().configure(**options)


class InputMonitor:
    """Audio stays in memory; only scalar measurements reach the interface.

    keep_audio (voice samples, voice_recorder.py): the sound is also kept in memory until recording() is read.
    """
    def __init__(self, config, boost_config=None, seconds=30, keep_audio=False):
        self.seconds = seconds
        self.kept = [] if keep_audio else None
        self.config = config
        self.boost_config = boost_config
        self.utility_status = ''
        self.stop_event = threading.Event()
        self.lock = threading.Lock()
        self.latest = None
        self.error = ''
        self.device = ''
        self.finished = False
        self.done = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True, name='Mio-Input-Test')
        self.thread.start()

    def run(self):
        utility = None
        try:
            import numpy as np
            import sounddevice as sd
            index = resolve_input_device(self.config, sd)
            device = sd.query_devices(index)
            self.device = f"{device['name']} — {sd.query_hostapis(device['hostapi'])['name']}"
            channels = input_channels(index, sd)
            sd.check_input_settings(device=index, channels=channels, dtype='float32', samplerate=SAMPLE_RATE)
            mixer = ChannelMixer()  # same level as the one Mio hears
            if self.stop_event.is_set():
                return
            if self.boost_config is not None:
                from microphone_test_process import TestMicroBoost
                utility = TestMicroBoost(self.boost_config)
                self.utility_status = 'Opening MicroBoost…'
                utility.start(self.stop_event)
                self.utility_status = utility.status
            if self.stop_event.is_set():
                return
            def callback(data, frames, timing, status):
                data = mixer.mix(data)
                if self.kept is not None:
                    self.kept.append(data[:, 0].copy())
                # Accumulate peaks between UI updates so short overloads are not lost.
                square = float(np.sum(np.square(data, dtype=np.float64)))
                peak = float(np.max(np.abs(data)))
                with self.lock:
                    old = self.latest or (0.0, 0, 0.0, False)
                    self.latest = (old[0] + square, old[1] + data.size,
                                   max(old[2], peak), old[3] or bool(status))
            with sd.InputStream(device=index, channels=channels, samplerate=SAMPLE_RATE,
                                blocksize=320 if self.kept is None else SAMPLE_RATE // 10, dtype='float32', callback=callback):
                deadline = time.monotonic() + self.seconds
                while not self.stop_event.wait(0.1) and time.monotonic() < deadline:
                    if utility and utility.process and utility.process.poll() is not None:
                        raise RuntimeError('MicroBoost closed before the test finished.')
        except Exception as error:
            self.error = str(error)
        finally:
            if utility is not None:
                try:
                    utility.close()
                except Exception as error:
                    self.error = (self.error + ' ' if self.error else '') + f'Unable to close test MicroBoost: {error}'
            self.finished = True
            self.done.set()

    def snapshot(self):
        with self.lock:
            latest, self.latest = self.latest, None
        return latest

    def recording(self):
        """Sound kept since the start (mono float32); read it once the monitor has finished."""
        import numpy as np
        return np.concatenate(self.kept) if self.kept else np.zeros(0, dtype=np.float32)

    def stop(self):
        self.stop_event.set()


def list_inputs(audio):
    """{label: (device name, backend)} of the microphones Mio can listen to."""
    found = {}
    for i, d in enumerate(audio.query_devices()):
        if d['max_input_channels'] < 1:
            continue
        api = audio.query_hostapis(d['hostapi'])['name']
        if api != INPUT_BACKEND:
            continue  # the same microphones again, through interfaces Mio does not use
        if d['name'].endswith(' - Input'):
            continue  # Windows' own default entry: already offered as "Windows default input"
        name = d['name'] + (' — ' + tr('sound from MicroBoost') if d['name'].startswith(CABLE) else '')
        found[name if name not in found else f'{name} [{i}]'] = (d['name'], api)
    return found


def level_advice(rms_db, peak_db, low_db, clipping, overflow):
    if clipping:
        return 'Clipping detected — reduce microphone or MicroBoost gain.'
    if overflow:
        return 'Audio overflow — close other microphone tests.'
    if peak_db > -6:
        return 'Peaks are too high — lower gain to leave headroom.'
    if rms_db < low_db:
        return 'Below the current gates — speak normally; raise gain if speech stays here.'
    return 'Level above the gates, with peak headroom. Check background noise during pauses.'


class LevelMeter(tk.Canvas):
    """Level bar with its low and high marks."""
    def __init__(self, parent, low_db=-50.0):
        super().__init__(parent, height=86, bg='#172335', highlightthickness=0)
        self.shown = (-80.0, -80.0, low_db)
        self.bind('<Configure>', lambda _event: self.show(*self.shown))

    def show(self, rms_db=-80.0, peak_db=-80.0, low_db=None):
        low_db = self.shown[2] if low_db is None else low_db
        self.shown = (rms_db, peak_db, low_db)
        self.delete('all')
        width = max(100, self.winfo_width())
        x = lambda db: 12 + (width - 24) * (max(-80, min(0, db)) + 80) / 80
        self.create_rectangle(12, 27, width-12, 51, fill='#27364b', outline='')
        color = '#d09b57' if rms_db < low_db else '#70b99b'
        if peak_db > -6: color = '#ce7682'
        self.create_rectangle(12, 27, x(rms_db), 51, fill=color, outline='')
        for value, label, col in ((low_db, f"{tr('Low')} {low_db:.1f}", '#e4ba7a'),
                                  (-6, tr('High') + ' −6', '#d999ad')):
            self.create_line(x(value), 22, x(value), 56, fill=col, width=2)
            self.create_text(x(value), 12, text=label, fill=col, anchor='e' if value == -6 else 'center')
        for value in (-80, -60, -40, -20, 0):
            self.create_text(x(value), 69, text=str(value), fill='#c5cbd6',
                             anchor='w' if value == -80 else 'e' if value == 0 else 'center')


class MicrophoneTest(ttk.Frame):
    """Test button, level bar and advice (Quick setup). Nothing is recorded."""
    def __init__(self, parent, audio_config, boost_config=lambda config: None, before=lambda: None):
        super().__init__(parent)
        self.audio_config, self.boost_config, self.before = audio_config, boost_config, before
        self.monitor = self.after_id = None
        self.clip_until = 0
        self.button = ttk.Button(self, text='Test microphone', command=self.toggle)
        self.button.pack(anchor='w', pady=(4, 4))
        config = audio_config()
        self.meter = LevelMeter(self, dbfs(max(config['vb_cable_gate_rms'], config['whisper_gate_rms'])))
        self.meter.pack(fill='x')
        self.feedback = StatusLabel(self, text='Not listening. Click Test microphone and speak normally.', wraplength=700, justify='left')
        self.feedback.pack(fill='x', pady=(2, 0))
        self.bind('<Destroy>', lambda event: self.stop(False) if event.widget is self else None, add='+')

    def toggle(self):
        if self.monitor is not None:
            self.stop()
            return
        self.before()
        config = self.audio_config()
        self.clip_until = 0
        self.monitor = InputMonitor(config, self.boost_config(config))
        self.button.configure(text=tr('Stop test'))
        self.feedback.configure(text='Opening the selected input…')
        self.poll()

    def poll(self):
        self.after_id = None
        monitor = self.monitor
        if monitor is None:
            return
        sample = monitor.snapshot()
        if sample:
            power, count, peak, overflow = sample
            if peak >= 0.999:
                self.clip_until = time.monotonic() + 2
            rms_db, peak_db = dbfs((power / count) ** 0.5), dbfs(peak)
            self.meter.show(rms_db, peak_db)
            self.feedback.configure(text=level_advice(rms_db, peak_db, self.meter.shown[2], time.monotonic() < self.clip_until, overflow))
        if monitor.finished:
            self.stop()
            if monitor.error:
                self.feedback.configure(text='Unable to test input: ' + monitor.error)
            return
        self.after_id = self.after(100, self.poll)

    def stop(self, show=True):
        if self.after_id is not None:
            self.after_cancel(self.after_id)
            self.after_id = None
        if self.monitor is None:
            return
        self.monitor.stop()  # its thread releases the microphone
        self.monitor.done.wait(1.0)
        self.monitor = None
        if show:
            self.meter.show()
            self.button.configure(text=tr('Test microphone'))
            self.feedback.configure(text='Test finished. No recording was saved.')


class MicrophoneSettings(ttk.Frame):
    def __init__(self, parent, value):
        super().__init__(parent, padding=8)
        self.template = copy.deepcopy(value)
        audio = value['Audio']
        self.monitor = None
        self.after_id = None
        self.clip_until = 0
        self.rms_db = self.peak_db = -80.0
        self.source = tk.StringVar(value=(tr('Windows default input') if audio.get('microphone_source') == 'default'
                                         else tr('Specific input device')))
        self.selected = tk.StringVar()
        self.device_map = {}
        self.initial_selection = None
        self.boost = tk.BooleanVar(value=value['MicroBoost']['launch_with_mio'])
        ttk.Label(self, text='Microphone connection', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        self.help('Choose your microphone, then click Test microphone and speak.')
        self.source_box = AnchoredSectionMenu(self, textvariable=self.source, state='readonly',
                                      values=(tr('Windows default input'), tr('Specific input device')))
        self.source_box.pack(fill='x', pady=(6, 4))
        self.source_box.bind('<<ComboboxSelected>>', self.source_changed)
        row = ttk.Frame(self)
        row.pack(fill='x')
        self.device_box = AnchoredSectionMenu(row, textvariable=self.selected, state='readonly', width=54)
        self.device_box.pack(side='left', fill='x', expand=True)
        self.device_box.bind('<<ComboboxSelected>>', lambda e: self.stop_test())
        ttk.Button(row, text='Refresh inputs', command=self.refresh).pack(side='right', padx=(6, 0))
        self.resolved = StatusLabel(self, text='', wraplength=550)
        self.resolved.pack(fill='x', pady=5)
        ttk.Checkbutton(self, text='Launch MicroBoost with Mio (optional)', variable=self.boost).pack(anchor='w', pady=5)
        self.route = StatusLabel(self, text='', wraplength=550, foreground='#e4ba7a', justify='left')
        self.route.pack(fill='x')
        from microboost_window import panel
        panel(self)
        self.help('MicroBoost makes a microphone that is too quiet louder. It is optional: if the test bar goes well above the left marker without it, leave it off.\n\n'
                  'The path of your voice: your microphone → MicroBoost → VB-CABLE → Mio. VB-CABLE is a virtual cable inside Windows.\n\n'
                  'To use it:\n'
                  '1. Check “Launch MicroBoost with Mio”.\n'
                  '2. Above, choose “Specific input device”, then the line “CABLE Output”. Otherwise Mio hears your microphone without the boost.\n'
                  '3. Click Save, then start Mio.\n'
                  '4. Click “Open MicroBoost settings”, choose your real microphone there and raise the boost little by little.\n'
                  '5. Click “Test microphone” and speak: stop raising as soon as the bar goes well above the left marker. If “Clipping” appears, lower the boost.\n\n'
                  'MicroBoost keeps one setting per microphone. It also makes the background noise louder: move the microphone closer first.\n\n'
                  'No “CABLE Output” line in the list? VB-CABLE is not installed: it is a separate free driver (vb-audio.com).')
        self.low_db = dbfs(max(audio['vb_cable_gate_rms'], audio['whisper_gate_rms']))
        ttk.Label(self, text='Sound level of the microphone',
                  font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(14, 3))
        self.meter = LevelMeter(self, self.low_db)
        self.meter.pack(fill='x')
        self.level = ttk.Label(self, text='RMS: —    Peak: —')
        self.level.pack(anchor='w', pady=4)
        self.feedback = StatusLabel(self, text='Not listening. Click Test microphone and speak normally.', wraplength=550)
        self.feedback.pack(fill='x')
        self.utility_label = StatusLabel(self, text='', wraplength=550, foreground='#475569')
        self.utility_label.pack(fill='x', pady=3)
        self.test_button = ttk.Button(self, text='Test microphone', command=self.toggle_test)
        self.test_button.pack(anchor='w', pady=6)
        self.help('Speak normally: the bar should move well above the left marker.')
        self.gates = {key: tk.StringVar(value=str(audio[key])) for key in ('vb_cable_gate_rms', 'whisper_gate_rms', 'vb_cable_gate_hold_ms')}
        self.bind('<Destroy>', self.destroyed, add='+')
        self.refresh()
        for variable in (self.source, self.selected, self.boost):
            variable.trace_add('write', self.check_route)
        self.check_route()

    def help(self, text, parent=None):
        label = ttk.Label(parent or self, text=text, wraplength=550, foreground='#475569', justify='left')
        label.pack(fill='x', pady=(3, 5))
        label.bind('<Configure>', lambda e: e.widget.configure(wraplength=max(200, e.width - 8)))

    def refresh(self):
        self.stop_test()
        try:
            import sounddevice as sd
            config = self.template['Audio']
            previous = self.selected.get()
            preferred = ''
            self.device_map = list_inputs(sd)
            for label, (name, api) in self.device_map.items():
                if name.startswith(config['microphone_name_prefix']) and api == config['microphone_hostapi']:
                    preferred = label
            self.device_box.configure(values=list(self.device_map))
            self.selected.set(previous if previous in self.device_map else preferred)
            if self.initial_selection is None:
                self.initial_selection = self.selected.get()
            if not self.selected.get():
                self.resolved.configure(text='Saved input is unavailable. Select an input or use Windows default.')
            else:
                self.resolved.configure(text='Device list refreshed. Use Test microphone to check the signal.')
        except Exception as error:
            self.resolved.configure(text=f'Unable to list inputs: {error}')
        self.source_changed()

    def check_route(self, *_args):
        """MicroBoost and VB-CABLE go together: say so when only one of the two is chosen."""
        cable = self.source.get() == tr('Specific input device') and self.selected.get().startswith(CABLE)
        text = ''
        if self.boost.get() and not cable:
            text = 'MicroBoost is on, but Mio does not listen to it: choose “CABLE Output” in the list above.'
        elif cable and not self.boost.get():
            text = '“CABLE Output” is chosen but MicroBoost is off: Mio will hear nothing. Check the box above, or choose your microphone.'
        self.route.configure(text=text)

    def source_changed(self, _event=None):
        self.stop_test()
        self.device_box.configure(state='readonly' if self.source.get() == tr('Specific input device') else 'disabled')
        if self.source.get() == tr('Windows default input'):
            self.resolved.configure(text='Uses the Windows default input when Test or Mio starts. '
                                   'Changing the Windows default requires restarting the stream.')

    def value(self):
        result = copy.deepcopy(self.template)
        audio = result['Audio']
        audio['microphone_source'] = 'default' if self.source.get() == tr('Windows default input') else 'device'
        if audio['microphone_source'] == 'device':
            selected = self.device_map.get(self.selected.get())
            if selected and self.selected.get() != self.initial_selection:
                audio['microphone_name_prefix'], audio['microphone_hostapi'] = selected
            # Preserve an unplugged saved input; Test reports it instead of silently falling back.
        for key, variable in self.gates.items():
            old = audio[key]
            audio[key] = type(old)(variable.get().strip())
        validate_audio(audio)
        result['MicroBoost']['launch_with_mio'] = self.boost.get()
        return result

    def draw(self):
        self.meter.show(self.rms_db, self.peak_db, self.low_db)

    def toggle_test(self):
        if self.monitor:
            self.stop_test()
            return
        try:
            settings = self.value()
            audio = settings['Audio']
        except (ValueError, TypeError) as error:
            messagebox.showerror(tr('Invalid microphone settings'), tr(str(error)), parent=self)
            return
        self.clip_until = 0
        self.rms_db = self.peak_db = -80
        self.monitor = InputMonitor(audio, settings['MicroBoost'] if self.boost.get() else None)
        self.utility_label.configure(text='Opening MicroBoost…' if self.boost.get() else 'MicroBoost is not used by this test.')
        self.test_button.configure(text=tr('Stop test'))
        self.feedback.configure(text='Opening the selected input…')
        self.poll()

    def poll(self):
        self.after_id = None
        monitor = self.monitor
        if monitor is None: return
        if monitor.utility_status:
            self.utility_label.configure(text=monitor.utility_status)
        if monitor.device: self.resolved.configure(text='Listening to: ' + monitor.device)
        sample = monitor.snapshot()
        if sample:
            power, count, peak, overflow = sample
            self.rms_db = dbfs((power / count) ** 0.5)
            self.peak_db = dbfs(peak)
            if peak >= 0.999: self.clip_until = time.monotonic() + 2
            status = level_advice(self.rms_db, self.peak_db, self.low_db, time.monotonic() < self.clip_until, overflow)
            self.level.configure(text=tr(f'RMS: {self.rms_db:.1f} dBFS    Peak: {self.peak_db:.1f} dBFS'))
            self.feedback.configure(text=status)
            self.draw()
        if monitor.finished:
            error = monitor.error
            self.stop_test()
            self.feedback.configure(text=('Unable to test input: ' + error if error else
                                          'Test finished. No recording was saved.'))
            return
        self.after_id = self.after(100, self.poll)

    def stop_test(self):
        if self.after_id is not None:
            self.after_cancel(self.after_id)
            self.after_id = None
        if self.monitor is not None:
            self.monitor.stop()
            if not self.monitor.done.wait(1.0):
                self.feedback.configure(text='Closing the microphone test and its MicroBoost window…')
                self.test_button.configure(state='disabled')
                self.after_id = self.after(100, self.poll)
                return False
            error = self.monitor.error
            self.monitor = None
            self.utility_label.configure(text='')
            self.feedback.configure(text=error or 'Test stopped. Microphone released; test MicroBoost closed if opened here.')
        self.test_button.configure(text=tr('Test microphone'), state='normal')
        return True

    def destroyed(self, event):
        if event.widget is self:
            if self.after_id is not None:
                self.after_cancel(self.after_id)
                self.after_id = None
            if self.monitor is not None:
                self.monitor.stop()
                self.monitor = None
