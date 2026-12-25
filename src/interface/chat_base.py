"""Two desktop windows around the unchanged service entry point."""



import sys as _identity_sys

from pathlib import Path as _IdentityPath

_identity_sys.path.insert(0, str(_IdentityPath(__file__).resolve().parent.parent / 'MainApp'))

from identity_settings import display_name

import ctypes

import json

import os

import re

import webbrowser

from urllib.parse import urlsplit

from pathlib import Path

import queue

import subprocess

import sys

import threading

import tkinter as tk

from tkinter.scrolledtext import ScrolledText

import uuid

from collections import OrderedDict



from chat_events import PREFIX
from i18n import set_text, tr  # interface language (Settings › General › Language)


class StatusText(tk.Label):
    """Label whose changing text follows the interface language."""

    def __init__(self, parent, **options):
        self.english_text = options.get('text', '')
        if 'text' in options:
            options['text'] = tr(options['text'])
        super().__init__(parent, **options)

    def configure(self, **options):
        if 'text' in options:
            self.english_text = options['text']
            options['text'] = tr(options['text'])
        return super().configure(**options)

    config = configure

    def retranslate(self):
        """The interface language was changed while the window is open."""
        self.configure(text=self.english_text)





ROOT = Path(__file__).resolve().parent.parent / 'MainApp'

LOG = ROOT.parent / "logs/details/mainapp.log"
ENGINE_STARTED = "==== Mio engine started ===="  # separates the sessions in the log

BG, FG = "#111827", "#eef2ff"

DISPLAY_CONFIG = ROOT / "config" / "interface_chat.json"





# Lines kept in the log window since Mio started (older lines drop off beyond this, to bound memory).
LOG_LINES = 20000


class ChatWindow:

    def __init__(self, auto_start=True):

        from tkinterdnd2 import TkinterDnD

        self.root = TkinterDnD.Tk()

        self.display_settings = {"transparency_percent": 0, "message_font_size": 13,

                                 "message_color": "#86efac", "window_width": 626, "window_height": 390, "force_chat_bottom": True,
                                 "voice_volume_percent": 70}

        try:

            self.display_settings.update(json.loads(DISPLAY_CONFIG.read_text(encoding="utf-8-sig")))

        except (OSError, ValueError, TypeError):

            pass

        self.opacity_save = None

        self.root.title("Mio MainApp — Chat")

        self.root.geometry(f"{int(self.display_settings['window_width'])}x{int(self.display_settings['window_height'])}")

        self.root.minsize(580, 260)

        self.root.configure(bg=BG)

        self.root.attributes("-topmost", True)

        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.token = uuid.uuid4().hex

        self.events = queue.Queue()

        self.log_lines = queue.Queue(maxsize=3000)

        self.messages = OrderedDict()

        self.generation = -1

        self.mode = "SLEEP MODE"

        self.process = None

        self.close_dispatching = False

        self.shutdown_requested = False

        bar = tk.Frame(self.root, bg=BG)

        bar.pack(fill="x", padx=10, pady=(3, 2))

        self.status = tk.Label(bar, text=self.mode, font=("Segoe UI", 18, "bold"),

                               bg=BG, fg="#a5b4fc", anchor="w")

        self.status.pack(side="left")

        self.child_status = tk.Label(bar, text="[NORMAL]", font=("Segoe UI", 10, "bold"),

                                     bg=BG, fg="#fcd34d")

        self.child_status.pack(side="left", padx=6)

        self.detail = tk.Label(bar, text='Starting…', bg=BG, fg="#9ca3af",

                               font=("Segoe UI", 9))

        self.detail.pack(side="left", padx=8)

        tk.Button(bar, text="Logs", command=self.show_logs, bg="#263449", fg=FG,

                  relief="flat", padx=12).pack(side="right")

        transparency = tk.Scale(bar, from_=0, to=60, orient="horizontal", length=95,

                                label="Transparency %", bg=BG, fg=FG,

                                troughcolor="#263449", highlightthickness=0,

                                font=("Segoe UI", 8), command=self.set_transparency)

        transparency.pack(side="right", padx=6)

        value = max(0, min(60, int(self.display_settings["transparency_percent"])))

        transparency.set(value)

        self.root.attributes("-alpha", 1 - value / 100)

        self.command_frame = tk.LabelFrame(

            self.root, text=" Voice commands ", bg=BG, fg="#c7d2fe",

            font=("Segoe UI", 9, "bold"), padx=4, pady=2)

        self.command_frame.pack(side="bottom", fill="x", padx=8, pady=(0, 3))

        self.context_status_row = tk.Frame(self.root,bg=BG)

        self.context_status_row.pack(side='bottom',fill='x',padx=8)

        self.context_status_row.columnconfigure(0,weight=1)

        self.context_counter = StatusText(self.context_status_row, text='Context: waiting for the next message.', bg=BG, fg='#9ca3af', anchor='w',justify='left',wraplength=0,height=2,font=('Segoe UI',8))

        self.context_counter.grid(row=0,column=0,sticky='nw')

        self.memory_activity = StatusText(self.context_status_row,text='Memory: waiting\n',bg=BG,fg='#9ca3af',anchor='nw',justify='left',width=36,height=2,wraplength=0,font=('Segoe UI',8))

        self.memory_activity.grid(row=0,column=1,sticky='ne',padx=(8,0))

        self.command_help = ScrolledText(

            self.command_frame, height=3, wrap="word", bg="#182233", fg="#dbeafe",

            font=("Segoe UI", 9), relief="flat", padx=5, pady=2, state="disabled")

        self.command_help.pack(fill="x")

        self.command_help.tag_configure("label", font=("Segoe UI", 9, "bold"),

                                        foreground="#f8fafc")

        self.command_help.configure(state="normal")

        self.command_help.insert("end", tr('Loading the configured commands…'))

        self.command_help.configure(state="disabled")

        self.chat = ScrolledText(self.root, wrap="word", bg=BG, fg=FG,

                                 font=("Segoe UI", int(self.display_settings["message_font_size"])), relief="flat",

                                 padx=8, pady=2, insertbackground=FG, state="disabled")

        # A double click in an empty chat would color a whole empty line.

        self.chat.bind('<<Selection>>', lambda _event: self.messages or self.chat.tag_remove('sel', '1.0', 'end'), add='+')

        self.chat.pack(fill="both", expand=True, padx=6, pady=(0, 2))

        self.chat.tag_configure("state", font=("Segoe UI", 10, "bold"), foreground="#c7d2fe")

        self.chat.tag_configure("stage", font=("Segoe UI", 10, "bold"), foreground="#93c5fd")

        self.chat.tag_configure("error", font=("Segoe UI", 10, "bold"),

                                foreground="#fecaca", background="#7f1d1d")

        self.chat.tag_configure("command", font=("Segoe UI", 10, "bold"),

                                foreground="#ffedd5", background="#9a3412")

        self.chat.tag_configure("user", background="#1f2937", lmargin1=8, lmargin2=8, rmargin=60,

                                spacing1=0, spacing3=0)

        self.chat.tag_configure("mio", background="#223954", lmargin1=60, lmargin2=60, rmargin=8,

                                spacing1=0, spacing3=0)

        self.chat.tag_configure("gap", font=("Segoe UI", 2), spacing1=0, spacing3=0)

        self.chat.tag_configure("message_text", foreground=self.display_settings["message_color"])

        self.chat.tag_configure('consultation_route', foreground='#fbbf24', font=('Segoe UI', 11, 'bold'))

        self.logs = tk.Toplevel(self.root)

        if os.environ.get("MIO_BACKGROUND_START") == "1":

            self.logs.withdraw()

        self.logs.title("Mio — Logs")

        self.logs.geometry("1050x650")

        self.logs.configure(bg=BG)

        self.logs.protocol("WM_DELETE_WINDOW", self.logs.withdraw)

        # Log window: everything since Mio started (up to LOG_LINES), until Clear empties it.
        header = tk.Frame(self.logs, bg=BG)
        header.pack(fill='x', padx=14, pady=10)
        tk.Label(header, text="TECHNICAL LOG", bg=BG, fg=FG, font=("Segoe UI", 16, "bold")).pack(side='left')
        self.log_follow = tk.BooleanVar(self.logs, value=True)
        def toggle_follow():
            self.log_follow.set(not self.log_follow.get())
            set_text(follow_button, 'Auto-scroll: on' if self.log_follow.get() else 'Auto-scroll: off')
            if self.log_follow.get():
                self.log_view.see('end')
        follow_button = tk.Button(header, text='Auto-scroll: on', command=toggle_follow, bg='#263449', fg=FG,
                                  relief='flat', padx=10)
        follow_button.pack(side='right', padx=(6, 0))
        def clear_log():
            self.log_view.configure(state='normal')
            self.log_view.delete('1.0', 'end')
            self.log_view.configure(state='disabled')
        tk.Button(header, text='Clear', command=clear_log, bg='#263449', fg=FG, relief='flat', padx=10).pack(side='right')
        self.log_view = ScrolledText(self.logs, wrap="word", bg="#090e18", fg="#d1d5db",

                                     font=("Consolas", 10 + __import__("log_policy").settings()["font_increase_points"]), state="disabled")

        self.log_view.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        from ui_interaction import attach

        attach(self.logs)

        if auto_start:

            self.root.after(100, self.start)

        self.root.after(75, self.pump)



    def set_transparency(self, value):

        percent = max(0, min(60, int(float(value))))

        self.root.attributes("-alpha", 1 - percent / 100)

        self.display_settings["transparency_percent"] = percent

        if self.opacity_save is not None:

            self.root.after_cancel(self.opacity_save)

        self.opacity_save = self.root.after(500, self.save_display_settings)



    def save_display_settings(self):

        self.opacity_save = None

        try:

            DISPLAY_CONFIG.write_text(json.dumps(self.display_settings, ensure_ascii=False, indent=2) + "\n",

                                      encoding="utf-8")

        except OSError as error:

            print(f"Chat settings not saved: {error}", file=sys.stderr)



    def show_logs(self):

        self.logs.deiconify()

        self.logs.attributes('-topmost', True)

        self.logs.lift()

        self.logs.after(250, lambda: self.logs.attributes('-topmost', False))



    def start(self):

        if self.shutdown_requested:

            return

        try:

            LOG.parent.mkdir(parents=True, exist_ok=True)

            env = dict(os.environ, MIO_UI_TOKEN=self.token, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")

            self.process = subprocess.Popen(

                [sys.executable, "-u", str(ROOT / "mio_main_app.py")], cwd=ROOT, env=env,

                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,

                encoding="utf-8", errors="replace", bufsize=1,

                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)

            threading.Thread(target=self.read_output, daemon=True, name="Mio-Chat-Logs").start()

            # Hide only the launcher console after the graphical windows exist.

            if os.name == "nt":

                kernel = ctypes.windll.kernel32

                kernel.GetConsoleWindow.restype = ctypes.c_void_p

                handle = kernel.GetConsoleWindow()

                if handle:

                    ctypes.windll.user32.ShowWindow(ctypes.c_void_p(handle), 0)

            self.root.lift()

        except Exception as exc:

            self.receive(dict(kind="error", key=uuid.uuid4().hex, text=f"Could not start: {exc}"))



    def read_output(self):

        process = self.process

        reader_token = self.token

        log = None

        try:

            try:

                from log_policy import LogFilter
                kept = LogFilter()
                LOG.parent.mkdir(parents=True, exist_ok=True)  # first start: no log folder yet
                log = LOG.open("a", encoding="utf-8", buffering=1)
                log.write(ENGINE_STARTED + "\n")

            except OSError as exc:

                self.events.put(dict(kind='error', key=uuid.uuid4().hex,

                                     text=f'Log writing unavailable: {exc}'))

            for line in process.stdout:

                if log is not None and kept.keep(line):

                    try:

                        log.write(line)

                    except OSError as exc:

                        log.close()

                        log = None

                        self.events.put(dict(kind='error', key=uuid.uuid4().hex,

                                             text=f'Log writing interrupted: {exc}'))

                if line.startswith(PREFIX):

                    try:

                        event = json.loads(line[len(PREFIX):])

                        if isinstance(event, dict) and event.get("token") == reader_token:

                            self.events.put(event)

                            continue

                    except (ValueError, TypeError):

                        pass

                try:

                    self.log_lines.put_nowait(line)

                except queue.Full:

                    # Full diagnostics stay on disk; only the window is bounded.

                    pass

        except Exception as exc:

            self.events.put(dict(kind="error", key=uuid.uuid4().hex, text=f"Reading the log: {exc}"))

        finally:

            if log is not None:

                log.close()

            code = process.wait()

            self.events.put(dict(kind="exit", code=code, pid=process.pid))



    def show_commands(self, groups):
        """Commands of the Controls panel, in the interface language; kept to write them again in another one."""
        self.command_groups = groups
        self.command_help.configure(state="normal")
        self.command_help.delete("1.0", "end")
        for i, group in enumerate(groups):
            if i:
                self.command_help.insert("end", "\n")
            self.command_help.insert("end", tr(group['label']) + " : ", "label")  # category in the interface language
            self.command_help.insert("end", " / ".join(group['phrases']) + " → " + tr(group['action']))
        self.command_help.configure(state="disabled")

    def receive(self, event):

        kind = event.get("kind")

        if kind == 'memory_debug':

            if event.get('token') == self.token:

                from memory_activity import update

                update(self.memory_activity,event)

            return

        if kind == 'exit':

            from memory_activity import stopped

            stopped(self.memory_activity)

        if kind == 'context_budget':

            budget = event.get('budget', {})

            if budget.get('purpose') == 'conversation':

                prefix = '' if budget.get('exact') else '≈ '

                if budget.get('image_budget'):

                    self.context_counter.configure(text=(

                        f"Text {prefix}{budget.get('text_tokens', 0)}/{budget.get('text_limit', 0)} · Images {budget.get('image_tokens', 0)}/{budget['image_budget']}\n"

                        f"Reply {budget.get('reserve', 0)} · Margin {budget.get('image_final_margin', 0)} · Total {budget.get('limit', 0)}"))

                else:

                    self.context_counter.configure(text=f"Context {prefix}{budget.get('input_tokens', 0)}/{budget.get('limit', 0)} tokens\nReply reserved: {budget.get('reserve', 0)} tokens")

            return

        generation = event.get("generation", self.generation)

        if generation < self.generation:

            return

        popup = getattr(self, 'commands_panel', None)
        if kind == 'command' and str(event.get('key', '')).startswith('command-') and popup is not None:
            return popup.command_line(event)  # in the small window at the top, never in the chat
        if kind == 'remove' and str(event.get('key', '')).startswith('command-') and popup is not None:
            return popup.drop_line(event['key'])
        if kind == 'command' and str(event.get('key', '')).startswith('command-'):
            # A line « Command »: shown and updated below, kept in no history.
            event = dict(event, stage=tr(str(event.get('stage', ''))), names=[tr(str(name)) for name in event.get('names', [])])
        elif kind in {'error', 'command'}:

            diagnostic = '[UI ' + kind.upper() + '] ' + str(event.get('text', '')) + '\n'

            try:

                self.log_lines.put_nowait(diagnostic)

            except queue.Full:

                pass

            try:

                with LOG.open('a', encoding='utf-8') as log:

                    log.write(diagnostic)

            except OSError:

                pass

            if kind == 'command':

                return

            # Replace any rejected transcription rather than keeping it as speech.

            self.messages.pop(event.get('key'), None)

            # The bubble always says why: the reason itself for the window's own messages, and under
            # Mio's "wakaranaii" for her engine. A purely technical line stays in the logs.
            bubble = 'error-reply-' + str(generation)
            reason = '' if event.get('technical') else tr(str(event.get('text', '')).strip())
            known = self.messages.get(bubble, {}).get('text', '')
            if event.get('interface'):
                bubble, shown, names = event.get('key') or uuid.uuid4().hex, reason, ['Interface']
            else:
                shown = 'wakaranaii\n' + reason if reason else known or 'wakaranaii'
                names = [{'GEMINI MODE': 'Gemini', 'GPT MODE': 'GPT'}.get(event.get('provider'), 'Mio')]

            event = dict(kind='message', key=bubble, generation=generation, mode=event.get('mode', self.mode),
                         provider=event.get('provider', ''), stage='FINAL TEXT', text=shown, mio=True, names=names)

            kind = 'message'

        elif (kind == 'message' and event.get('mio')

              and str(event.get('key', '')).startswith('auto-')

              and re.sub(r'[\s.!！。…]+', '', event.get('text', '')) in {'わからない', 'わからないい'}):

            # The voiced fallback updates the same generic bubble, without a duplicate.

            known = self.messages.get('error-reply-' + str(generation), {}).get('text', '')
            event = dict(event, key='error-reply-' + str(generation), text=known or 'wakaranaii')

        elif kind == 'message' and event.get('names') in (['Interface'], ['Liaison']):

            event = dict(event, text=tr(event.get('text', '')))  # program notices follow the interface language

        if kind == "commands":

            self.show_commands(event.get("groups", []))

        elif kind == "state":

            refresh_history = generation > self.generation

            self.generation = generation

            self.mode = event["mode"]

            self.status.configure(text=self.mode, fg="#86efac" if self.mode == "ACTIVE MODE" else "#a5b4fc")

            label = {"Child": "[CHILD]", "Adult": "[ADULT]", "Normal": "[NORMAL]"}

            family_label = label.get(event.get('family_mode'), '[CHILD]' if event.get('child_mode') else '[NORMAL]')
            if event.get('family_mode') == 'Adult' and event.get('mode_name'):
                family_label = '[' + event['mode_name'].upper() + ']'  # name chosen in General > Family modes

            if event.get('ready'):

                self.transition_state = None

            transition = getattr(self, 'transition_state', None) or (None if event.get('ready') else 'LOADING')

            colors = {'LOADING': '#60a5fa', 'RELOAD': '#c084fc', 'SHUT DOWN': '#fb923c', 'ERROR': '#f87171'}

            # Child mode must be seen at a glance (French only, safe outfit): big and red.
            child = not transition and family_label == '[CHILD]'
            self.child_status.configure(text=('[' + transition + ']' if transition else
                                              '[CHILD MODE]' if child else family_label)

                                        + '  ·  ' + event.get('provider', 'MIO LOCAL'),

                                        fg='#ef4444' if child else colors.get(transition, '#fbbf24'),
                                        font=('Segoe UI', 13 if child else 9, 'bold'))

            if not self.shutdown_requested:

                self.detail.configure(text='')

            if refresh_history:
                self.messages = OrderedDict((k, v) for k, v in self.messages.items()
                                            if v.get("stage") != "PRE-PROCESSING")
                self.render()

        elif kind == 'close_result':

            self.close_dispatching = False

            if event.get('error'):

                self.shutdown_requested = False

                self.receive(dict(kind='error', key=uuid.uuid4().hex, text=event['error']))

            else:

                self.detail.configure(text='Shutdown requested from the launcher…')

        elif kind == 'silent':  # Mio says nothing: why, beside the sentence's stage
            if event['key'] in self.messages:
                self.messages[event['key']]['silent'] = tr('Mio is silent: ') + tr(str(event.get('reason', '')))
                self.render()
        elif kind == 'decision':  # Mio's own decision on a spoken sentence; nothing shown when she answers
            label = {'SILENCE': 'Not for Mio', 'ASK': 'Mio asks to speak'}.get(event.get('decision'))
            if label and event['key'] in self.messages:
                self.messages[event['key']]['silent'] = tr(label)
                self.render()
        elif kind == 'remove':

            if event['key'] in self.messages:

                self.messages.pop(event['key'])

                self.render()

        elif kind in {"message", "error", "command"}:

            entry = dict(event)

            entry.setdefault("mode", self.mode)

            if kind == "error":

                entry['stage'] = 'ERROR'

                entry.setdefault('names', ['Mio'])

                entry.setdefault('mio', True)

            self.messages[event["key"]] = entry

            while len(self.messages) > 120:

                self.messages.popitem(last=False)

            self.render()

        elif kind == "exit":

            self.child_status.configure(text="")

            self.mode = "SLEEP MODE"

            self.status.configure(text=self.mode, fg="#a5b4fc")

            self.detail.configure(text='MainApp stopped')

            if event["code"]:

                self.receive(dict(kind="error", key=uuid.uuid4().hex,

                                  text='Mio’s engine stopped. Details are in the Logs window.'))



    def render(self):

        selection = tuple(str(index) for index in self.chat.tag_ranges('sel')[:2])

        selected = self.chat.get(*selection) if selection else ''

        position = self.chat.index('@0,0')

        previous_scroll = getattr(self, '_chat_scroll_job', None)

        if previous_scroll is not None:

            self.root.after_cancel(previous_scroll)

            self._chat_scroll_job = None

        self.chat.configure(state="normal")

        self.chat.tag_remove('trailing_empty', '1.0', 'end')

        self.chat.delete("1.0", "end")

        self.chat_image_refs = []
        self.chat._mio_image_paths = {}

        visible_images = {path for item in self.messages.values() for path in item.get('images', [])}

        self.chat_image_cache = {path: photo for path, photo in getattr(self, 'chat_image_cache', {}).items()

                                 if path in visible_images}

        for tag in self.chat.tag_names():

            if tag.startswith('source-'):

                self.chat.tag_delete(tag)

        link_count = 0

        for item_index, item in enumerate(self.messages.values()):

            if item_index:

                self.chat.insert("end", "\n", "gap")

            side = "mio" if item.get("mio") else "user"

            provider = (' · ' + item['provider']) if item.get('provider') else ''

            self.chat.insert("end", f"[{item['mode']}{provider}] ", (side, "state"))

            tag = ("error" if item["stage"] == "ERROR" else

                   "command" if item.get("kind") == "command" else "stage")

            self.chat.insert("end", f"[{item['stage']}]", (side, tag))
            if item.get('silent'):
                self.chat.insert('end', ' · ' + item['silent'], (side, 'state'))
            self.chat.insert('end', '\n', (side, tag))

            route = item.get('consultation_route', ())

            if len(route) == 2:

                self.chat.insert('end', f'{route[0]} → {route[1]}\n', (side, 'consultation_route'))

            # UI label only: never rewrite response text, speech or identities.

            names = " / ".join(display_name(name)

                               for name in item.get("names", [])) or "Interlocuteur"

            self.chat.insert("end", f"{names} : ", (side,))

            text = re.sub(r'\n[ \t]*\n+', '\n', item.get('text', '').strip())

            start = self.chat.index('end-1c')

            self.chat.insert('end', text + '\n', (side, 'message_text'))

            if item.get('images_expired'):

                self.chat.insert('end', '[Screenshots cleared at 6 a.m.]\n', side)

            for image_path in item.get('images', []):

                try:

                    from chat_images import validate as validate_images

                    from PIL import Image, ImageTk

                    photo = self.chat_image_cache.get(image_path)

                    if photo is None:

                        validate_images([image_path])

                        with Image.open(image_path) as original:

                            thumbnail = original.copy()

                        thumbnail.thumbnail((180, 100))

                        photo = ImageTk.PhotoImage(thumbnail, master=self.root)

                        self.chat_image_cache[image_path] = photo

                    self.chat_image_refs.append(photo)

                    image_name = self.chat.image_create('end', image=photo)
                    self.chat._mio_image_paths[image_name] = image_path

                    self.chat.insert('end', '\n', side)

                except (OSError, ValueError, tk.TclError):

                    self.chat.insert('end', '[Capture indisponible]\n', side)

            for number, source in enumerate(item.get('sources', []), 1):

                url = source.get('url', '')

                try:

                    parsed = urlsplit(url)

                except (ValueError, TypeError):

                    continue

                if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:

                    continue

                link_count += 1

                tag = 'source-' + str(link_count)

                self.chat.tag_configure(tag, foreground='#a5b4fc', underline=True)

                self.chat.tag_bind(tag, '<Button-1>', lambda event, url=url: webbrowser.open(url))

                self.chat.tag_bind(tag, '<Enter>', lambda event: self.chat.configure(cursor='hand2'))

                self.chat.tag_bind(tag, '<Leave>', lambda event: self.chat.configure(cursor='xterm'))

                for match in re.finditer(r'\[' + str(number) + r'\]', text):

                    self.chat.tag_add(tag, f'{start}+{match.start()}c', f'{start}+{match.end()}c')

                title = ' '.join(str(source.get('title') or url).split())

                self.chat.insert('end', f'[{number}] {title}\n', (side, tag))

        # Keep the colored newline so the last message fills the complete row.

        # Hide only Tk's trailing empty paragraph to avoid extra bottom space.

        if self.messages:

            self.chat.tag_configure('trailing_empty', elide=True)

            self.chat.tag_add('trailing_empty', 'end-1c', 'end')

        # Kept only on the same words: the chat may have changed under it.

        if selection and (selected.strip() or not selected) and self.chat.get(*selection) == selected:  # '': a picture

            self.chat.tag_add("sel", *selection)

        # Selection must stay above message backgrounds and text colors.

        self.chat.tag_raise("sel")

        self.chat.configure(state="disabled")

        def restore_view():
            self._chat_scroll_job = None
            # The saved checkbox is the only follow policy.
            self.chat.count('1.0', 'end', 'update', 'ypixels')
            if self.display_settings['force_chat_bottom']:
                self.chat.yview_moveto(1.0)
            else:
                self.chat.yview(position)

        # Restore immediately too, so rebuilding text does not flash the top.
        restore_view()
        self._chat_scroll_job = self.root.after_idle(restore_view)



    def alive(self):
        """The window still exists; False once closed, when even asking raises an error."""
        try:
            return bool(self.root.winfo_exists())
        except tk.TclError:
            return False

    def pump(self):
        try:

            for _ in range(100):

                try:

                    self.receive(self.events.get_nowait())

                except queue.Empty:

                    break

                except Exception:
                    import traceback
                    traceback.print_exc()


                if not self.alive():

                    return

            batch = []

            for _ in range(200):

                try:

                    line = self.log_lines.get_nowait()

                    from log_policy import audit, display_line

                    audit(line)

                    visible = display_line(line)

                    if visible:

                        batch.append(visible)

                except queue.Empty:

                    break

            if batch:

                bottom = self.log_view.yview()[1] >= .98

                self.log_view.configure(state="normal")

                self.log_view.insert("end", "".join(batch))

                excess = int(self.log_view.index("end-1c").split(".")[0]) - LOG_LINES

                if excess > 0:

                    self.log_view.delete("1.0", f"{excess + 1}.0")

                self.log_view.configure(state="disabled")

                if self.log_follow.get() and not self.log_view.tag_ranges("sel"):

                    self.log_view.see("end")

        finally:
            if self.alive():
                self.root.after(75, self.pump)



    def close(self):

        if self.close_dispatching:

            return

        self.close_dispatching = True

        self.shutdown_requested = True

        self.detail.configure(text='Opening the shutdown launcher…')

        threading.Thread(target=self.launch_shutdown, daemon=True,

                         name='Mio-Chat-Shutdown').start()



    def launch_shutdown(self):
        # In Mio Chat App the main window owns every service (see interface/runtime.py):
        # closing it stops the whole session. This standalone window cannot do that itself.
        self.events.put(dict(kind='close_result',
                             error='Close the main Mio window to stop all services.'))





if __name__ == "__main__":

    ChatWindow().root.mainloop()

