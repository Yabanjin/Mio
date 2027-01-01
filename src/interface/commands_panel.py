"""Voice commands shown inside the chat: what can be said to Windows, what was heard, and the list to edit.

A row can be clicked instead of said; the action is the same code (PcCommands/pc_commands.py). The panel covers the right side of
the conversation and scrolls; reduced, it only shows the starred commands: the window keeps its size (narrow or full screen) and the messages stay visible on the left.
"""
import json
import sys
import threading
import re
import tkinter as tk
from pathlib import Path
from tkinter import filedialog

from chat_base import FG
from i18n import tr, translate_tree
from settings_store import ROOT, read, write

sys.path.append(str(ROOT / 'PcCommands'))
import apps
import pc_commands

PANEL, FIELD, MUTED, LINE = '#182233', '#223049', '#94a3b8', '#68627f'
EXPLAINED, SAID = '#b5f4cf', '#ffffff'  # green of the buttons that are on, then white; same letters as the commands at the bottom of the chat
DEVICES_MS = 5000  # screens and sound outputs looked at again
DONE, FAILED, STAR = '#86efac', '#fca5a5', '#fcd34d'
LEAST = 440  # pixels; the panel is as wide as the window of Mio at its smallest
LIT_MS = 4000
COLD_ANSWER_MS = 30000  # the shutdown question before Mio is started
FLASH_MS = 1000  # small sound panel after a change of volume or output
COMMAND_MS = 2000  # a command said stays shown this long after it is done
ENDED = {'COMMAND DONE': DONE, 'COMMAND NOT DONE': FAILED, 'COMMAND CANCELLED': MUTED, 'COMMAND REFUSED': FAILED}
FONT = ('Segoe UI', 9)
READ, SAY = ('Segoe UI', 9), ('Segoe UI', 9, 'bold')  # list: what it does, then what to say
TRIGGERS = ROOT / 'MainApp/trigger'


def quoted(words):
    """Quotation marks of the command language."""
    return '« ' + words + ' »' if pc_commands.LANGUAGE == 'fr' else '“' + words + '”'


def mio_sentences():
    """Stop, wake, sleep, GPT, Gemini...: a PC command may not use the same words."""
    said = [line.split('#', 1)[0].strip() for path in TRIGGERS.rglob('phrases.txt') for line in path.read_text(encoding='utf-8-sig').splitlines()]
    return [phrase for phrase in said if phrase] + routing_sentences()


def routing_sentences():
    try:
        value = read(ROOT / 'settings/online/routing.json')
    except (OSError, ValueError):
        return []
    found, left = [], [value]
    while left:
        item = left.pop()
        left += list(item.values()) if isinstance(item, dict) else item if isinstance(item, list) else []
        found += [item] if isinstance(item, str) and ' ' in item else []
    return found


class CommandsPanel:
    def __init__(self, app):
        self.app, self.root = app, app.root
        self.frame = None
        self.chat = app.chat.frame
        self.rows, self.unknown, self.width, self.later, self.needed, self.output = {}, [], 0, None, 0, ''
        self.flashed = self.flash_end = None
        self.said, self.said_lines = None, {}  # the commands being said, at the top of the conversation
        self.asking = None  # a loud volume or a shutdown waiting for Yes or No
        self.cold_question = None  # the same shutdown question before Mio is started: the window alone answers it
        self.commands = pc_commands.Commands()
        self.reduced = self.commands.config.get('reduced', False)
        self.titles = {}
        self.devices = self.plugged()  # screens and sound outputs: an unplugged screen changes the sentences
        self.root.after(DEVICES_MS, self.watch)

    @property
    def shown(self):
        return self.frame is not None

    def toggle(self):
        self.hide() if self.shown else self.show()

    def show(self, reduced=None):
        if reduced is not None and reduced != self.reduced:
            self.reduced = reduced
            self.keep(reduced=reduced)
        if self.shown:
            return self.list()
        self.refresh_outputs()
        self.frame = tk.Frame(self.root, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        self.width, self.later, self.needed = 0, None, 0
        self.place()
        self.follow = self.chat.bind('<Configure>', lambda _e: self.place(), add='+')
        self.list()
        self.tell_open()

    def hide(self):
        if not self.shown:
            return
        self.chat.unbind('<Configure>', self.follow)
        self.frame.destroy()
        self.frame, self.rows, self.width, self.titles = None, {}, 0, {}
        self.tell_open()

    def place(self):
        if not self.shown:
            return
        space = self.chat.winfo_width()
        width = min(space, max(self.root.minsize()[0], LEAST))
        space = self.chat.winfo_height()
        height = min(space, self.needed) if self.reduced and self.needed else space
        self.frame.place(in_=self.chat, relx=1.0, y=0, anchor='ne', width=width, height=height)
        self.frame.lift()
        changed, self.width = self.width and self.width != width, width
        if changed and self.rows:  # the words are laid out again for the new width, once it is stable
            if self.later:
                self.root.after_cancel(self.later)
            self.later = self.root.after(150, self.again)

    @staticmethod
    def plugged():
        """What can be plugged in or out: the numbers of the screens and the sound outputs."""
        try:
            return tuple(number for number, _place in pc_commands.screens()), tuple(key for key, _name, _default in pc_commands.outputs())
        except OSError:
            return None

    def watch(self):
        """Every few seconds: a screen or a headset plugged in or out, and Vosk learns the new sentences.
        A thread looks (Windows may be slow to answer); the comparison is made here, in the loop of the window."""
        seen, self.seen = getattr(self, 'seen', None), None
        if seen is not None and seen != self.devices:
            self.devices = seen
            self.devices_changed()
        threading.Thread(target=lambda: setattr(self, 'seen', self.plugged()), daemon=True, name='Mio-Devices').start()
        self.root.after(DEVICES_MS, self.watch)

    def devices_changed(self):
        self.refresh_outputs()
        if self.shown:
            self.list()

    def refresh_outputs(self):
        """A headset may have been plugged in since: Vosk then learns its sentence."""
        fresh = pc_commands.Commands()
        if any([i['target'] for i in fresh.config[key]] != [i['target'] for i in self.commands.config[key]] for key in ('outputs', 'screens')):
            self.commands = fresh
            self.tell_mio()
        try:
            self.output = next((key for key, _name, default in pc_commands.outputs() if default), '')
        except OSError:
            self.output = ''

    def keep(self, **changes):
        """Stars and size of the panel: nothing Mio or Vosk needs to read again."""
        self.commands.config.update(changes)
        try:
            write(pc_commands.CONFIG, {**pc_commands.load(), **changes})
        except (OSError, ValueError) as error:
            self.app.detail.configure(text=tr(str(error)))

    def star(self, row):
        stars = [i for i in self.commands.config.get('favorites', [])]
        stars.remove(row['id']) if row['id'] in stars else stars.append(row['id'])
        self.keep(favorites=stars)
        place = self.canvas.yview()[0]
        self.list()
        self.canvas.update_idletasks()
        self.canvas.yview_moveto(place)

    def star_label(self, parent, row, background):
        starred = row['id'] in self.commands.config.get('favorites', [])
        label = tk.Label(parent, text='★' if starred else '☆', bg=background, fg=STAR if starred else MUTED, font=FONT, cursor='hand2', padx=2, pady=0)
        label.bind('<Button-1>', lambda _e: self.star(row))
        return label

    def again(self):
        self.later = None
        if self.shown and self.rows:
            self.list()

    # ---------- common parts ----------
    def button(self, parent, text, command, **options):
        return tk.Button(parent, text=text, command=command, **{**dict(bg='#334155', fg=FG, activebackground='#475569', activeforeground=FG, relief='flat',
                         borderwidth=0, padx=6, pady=1, font=FONT, cursor='hand2'), **options})

    def page(self, title):
        """Empty panel with its title; returns (bar of the title, scrolled area, bar at the bottom)."""
        for child in self.frame.winfo_children():
            child.destroy()
        self.rows = {}
        bar = tk.Frame(self.frame, bg=PANEL)
        bar.pack(fill='x', padx=8, pady=(6, 2))
        tk.Label(bar, text=title, bg=PANEL, fg='#a5b4fc', font=('Segoe UI', 11, 'bold')).pack(side='left')
        bottom = tk.Frame(self.frame, bg=PANEL)
        bottom.pack(side='bottom', fill='x', padx=8, pady=6)
        holder = tk.Frame(self.frame, bg=PANEL)
        holder.pack(fill='both', expand=True, padx=(8, 2))
        scroll = tk.Scrollbar(holder, orient='vertical', width=14, borderwidth=0)
        canvas = tk.Canvas(holder, bg=PANEL, highlightthickness=0, yscrollcommand=scroll.set)
        scroll.configure(command=canvas.yview)
        scroll.pack(side='right', fill='y')
        canvas.pack(side='left', fill='both', expand=True)
        area = tk.Frame(canvas, bg=PANEL)
        inner = canvas.create_window(0, 0, anchor='nw', window=area)
        area.bind('<Configure>', lambda _e: canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>', lambda e: canvas.itemconfigure(inner, width=e.width))
        self.canvas = canvas
        return bar, area, bottom

    def finish(self):
        """Interface language and mouse wheel, once the page is written."""
        translate_tree(self.frame)

        def wheel(event):
            self.canvas.yview_scroll(-1 if event.delta > 0 else 1, 'units')
            return 'break'

        def visit(widget):
            widget.bind('<MouseWheel>', wheel)
            for child in widget.winfo_children():
                visit(child)
        visit(self.frame)

    def heading(self, area, text):
        title = tk.Label(area, text=text, bg=PANEL, fg='#fcd34d', font=('Segoe UI', 10, 'bold'), anchor='w')
        title.pack(fill='x', pady=(10, 1))
        return title

    # ---------- the list ----------
    def list(self):
        bar, area, bottom = self.page('Favorites' if self.reduced else 'Voice commands')
        self.button(bar, '×', self.hide, padx=8).pack(side='right')
        if self.reduced:
            self.button(bar, 'All', lambda: self.show(reduced=False)).pack(side='right', padx=4)
        else:
            self.button(bar, 'Edit', self.edit).pack(side='right', padx=4)
            self.button(bar, '★', lambda: self.show(reduced=True), fg=STAR).pack(side='right')
        group, explained, self.titles, shown = None, None, {}, set()
        favorites = self.commands.config.get('favorites', [])
        rows = [row for row in self.commands.rows if row['id'] in favorites] if self.reduced else self.commands.rows
        if not rows:
            tk.Label(area, text='No favorite yet: open “All” and click a star.', bg=PANEL, fg=MUTED, font=FONT, anchor='w', justify='left',
                     wraplength=max(200, self.width - 50)).pack(fill='x', pady=8)
        if not self.reduced:
            volume = self.shape('volume.set')[0]
            tk.Label(area, text=tr('Say a sentence written in white, and it is done. You can also click the ones with a star. The words in brackets are yours to choose: {0} is said {1}.')
                     .format(volume, quoted(self.commands.example('volume.set'))), bg=PANEL, fg=FG, font=READ, anchor='w', justify='left',
                     wraplength=max(200, self.width - 50)).pack(fill='x', pady=(4, 0))
        for row in rows:
            if self.reduced:
                self.row(area, row)
                continue
            if row['group'] != group:
                group = row['group']
                self.titles[group] = self.heading(area, group)
                about = ' '.join(tr(part) for part in (pc_commands.ABOUT.get(group), pc_commands.NEEDED.get(group)) if part)
                if about:
                    tk.Label(area, text=about,
                             bg=PANEL, fg=STAR, font=READ, anchor='w', justify='left', wraplength=max(200, self.width - 50)).pack(fill='x')
            if row['id'].partition(':')[0] != explained:  # what it does, just above what is said
                explained = row['id'].partition(':')[0]
                tk.Label(area, text=tr(row['does']) + self.filling(explained), bg=PANEL, fg=EXPLAINED, font=READ, anchor='w', justify='left',
                         wraplength=max(200, self.width - 50)).pack(fill='x', pady=(7, 0))
            if self.general(area, row, shown):
                continue
            self.row(area, row)
        listening = self.commands.config['enabled']
        self.button(bottom, 'Voice: on' if listening else 'Voice: off', self.switch, bg='#315f50' if listening else '#263449',
                    fg='#b5f4cf' if listening else '#a9b7ca').pack(side='left')
        self.note = tk.Label(bottom, text='Say the keyword, or click it.', bg=PANEL, fg=FG, font=FONT, anchor='w', justify='left', wraplength=max(200, self.width - 130))
        self.note.pack(side='left', fill='x', expand=True, padx=6)
        self.finish()
        self.frame.update_idletasks()
        self.needed = area.winfo_reqheight() + bar.winfo_reqheight() + bottom.winfo_reqheight() + 28 if self.reduced else 0
        self.place()

    HOLES = {'app': '(app)', 'screen': '(number)', 'to': '(number)', 'tab': '(number)', 'folder': '(folder)', 'place': '(number)',
             'group': '(title)', 'level': '(level)', 'number': '(number)', 'text': '(text)'}

    def shape(self, action):
        """The ways to say a command, with the kind of word to choose in brackets: « volume (number) »."""
        holes = dict(self.HOLES, number='(page number)') if action == 'web.number' else self.HOLES
        return [quoted(' '.join(re.sub(r'\{(\w+)\}', lambda hole: ' ' + tr(holes.get(hole[1], '(…)')) + ' ', template).split()))
                for template in self.commands.waiting_first(action)]

    def general(self, area, row, shown):
        """A command with a word to choose: one line, with the kind of word in brackets (“open (app) on screen (number)”),
        never the list of every name or number. The names stay in Edit. Sound outputs and screenshots keep their lines
        with the name of each device. True when the row is one of them."""
        action = row['id'].partition(':')[0]
        word = pc_commands.ACTIONS[action][2]
        if not word or action in ('output.use', 'screen.shot'):
            return False
        if action in shown:
            return True
        shown.add(action)
        forms = self.shape(action)
        label = tk.Label(area, text=forms[0], bg=PANEL, fg=SAID, font=SAY, anchor='w', cursor='hand2' if word == 'text' else '')
        label.pack(fill='x', pady=(1, 0))
        also = tr('Also: ') + ', '.join(forms[1:]) if forms[1:] else ''
        label.bind('<Enter>', lambda _e: self.note.configure(text=tr(row['does']) + ('  ·  ' + also if also else '')))
        if word == 'text':  # the free words are typed in the message box
            label.bind('<Button-1>', lambda _e: self.click(row))
        return True

    def filling(self, action):
        """Added to the explanation when there are words to choose: a sentence ready to be said."""
        word = pc_commands.ACTIONS[action][2]
        if not word or action in ('output.use', 'screen.shot'):
            return ''
        text = '. ' + tr('Example: ') + quoted(self.commands.example(action, tr(pc_commands.SAMPLES.get(action, ''))))
        if self.commands.waits(action):
            text += '. ' + tr('You can also say only {0}: you then have 10 seconds to start talking').format(quoted(self.commands.example(action)))
        return text

    def row(self, area, row):
        line = tk.Frame(area, bg=PANEL, cursor='hand2')
        line.pack(fill='x', pady=1)
        deaf = bool(row['phrases']) and all(p in self.unknown for p in row['phrases'])
        # What is said is the user's own text: never translated.
        said = tk.Label(line, text=quoted(row['shown'][0]), bg=PANEL, fg=MUTED if deaf else SAID, font=SAY, anchor='w')
        self.star_label(line, row, PANEL).pack(side='left')
        said.pack(side='left')
        output = row['id'].startswith(('output.', 'screen.shot'))
        usual = ('● ' if row['id'] == 'output.use:' + self.output else '') + row['name'][:24] if output else 'click only' if deaf else '0 → 100' if row['id'] in ('volume.set', 'voice.set') else ''
        state = tk.Label(line, text=usual, bg=PANEL, fg=MUTED, font=('Segoe UI', 8), anchor='e')
        state.pack(side='right', padx=(4, 6))
        self.rows[row['id']] = (line, said, state, state.cget('text'))
        for widget in (line, said, state):
            widget.bind('<Button-1>', lambda _e: self.click(row))
            widget.bind('<Enter>', lambda _e: self.tell(row, deaf))

    def tell(self, row, deaf):
        others = [quoted(p) for p in row['shown'][1:]]
        text = tr('Vosk does not know one of these words. Choose others with Edit.') if deaf else tr('Also: ') + ', '.join(others) if others else tr(row['does']) + (' ' + row['name'] if row['name'] else '')
        self.note.configure(text=text)

    def click(self, row):
        """Clicking works without voice and before Mio is started."""
        if row['id'] == 'text.write':
            return self.app.draft.focus_set()
        if row['id'].startswith('confirm.'):
            return self.answer(row['id'] == 'confirm.yes')
        if pc_commands.ACTIONS[row['id'].partition(':')[0]][2] == 'text':  # the free words are typed in the message box
            before = self.commands.config['sentences'][row['id']][0].partition('{text}')
            self.app.draft.delete('1.0', 'end')
            self.app.draft.insert('end', before[0] + before[2])
            self.app.draft.mark_set('insert', f'end-1c-{len(before[2])}c')  # pictures may come first
            self.app.draft.focus_set()
            return
        argument = 30 if row['id'] in ('volume.set', 'voice.set') else None
        commands = self.commands

        def act():
            done, text = commands.run(row['id'], argument)
            self.app.events.put({'kind': 'pc_command', 'id': row['id'], 'done': done, 'text': text, 'argument': argument})
        threading.Thread(target=act, daemon=True, name='Mio-PC-Click').start()

    def result(self, event):
        """A command was said, typed or clicked: the panel obeys, and shows what happened."""
        identifier, done = event.get('id', ''), event.get('done')
        if identifier == 'panel.open':
            return self.show(reduced=False)
        elif identifier == 'panel.favorites':
            return self.show(reduced=True)
        elif identifier == 'panel.close':
            return self.hide()
        elif identifier.startswith('panel.group:'):
            if not self.shown or self.reduced:
                self.show(reduced=False)
            title = self.titles.get(identifier.partition(':')[2])
            if title is not None:
                self.canvas.update_idletasks()
                self.canvas.yview_moveto(title.winfo_y() / max(1, self.canvas.bbox('all')[3]))
            return
        elif identifier in ('panel.down', 'panel.up'):
            if not self.shown:
                self.show()
            first, last = self.canvas.yview()
            step = (last - first) * 2 / 3  # two thirds of what is seen, as on web pages
            self.canvas.yview_moveto(max(0.0, first + (step if identifier == 'panel.down' else -step)))
            return
        elif identifier == 'mio.start':
            if self.app.busy:
                event = {**event, 'text': 'Mio is already started'}
            else:
                self.app.start_services()
        elif identifier == 'mio.stop':
            if not self.app.closing:  # said twice: already closing, never a forced stop
                self.app.close()  # as the cross of the window, whether Mio is running or not
            return
        elif identifier == 'voice.set':
            if event.get('argument') is None or not hasattr(self.app, 'voice_volume_to'):
                done, event = False, {**event, 'text': 'Start Mio first'}
            else:
                self.voice_percent = int(event['argument'])
                self.app.voice_volume_to(self.voice_percent)
        elif identifier.startswith('text.'):
            self.app.say_in_draft(identifier[5:], event.get('argument'))
        elif identifier.startswith('screen.'):
            number = int(identifier.partition(':')[2])
            try:
                if identifier.startswith('screen.shot'):
                    self.app.image_input.screenshot(number)
                    event = {**event, 'text': 'Screenshot in your message'}
                else:
                    done = self.app.image_input.remove(number)
                    event = {**event, 'text': 'Picture removed' if done else 'No picture with this number'}
            except (OSError, ValueError) as error:
                done, event = False, {**event, 'text': str(error)}
                if identifier.startswith('screen.shot') and self.app.image_input.full():
                    self.flash('screen.full')
        text = tr(event.get('text') or '')
        if done and identifier.startswith(('volume.', 'output.', 'voice.')):
            self.flash(identifier)
        if identifier not in self.rows:
            if text:
                self.app.detail.configure(text=text)
            return
        if done and identifier.startswith('output.'):
            self.output = identifier.partition(':')[2]
            self.list()
        line, said, state, usual = self.rows[identifier]
        parts = [widget for widget in (line, said, state) if widget is not None]
        usual_color = line.cget('bg') if line.cget('bg') in (PANEL, FIELD) else FIELD if state is None else PANEL
        for widget in parts:
            widget.configure(bg='#1f6b52' if done else '#7f2d3f')
        if state is not None:
            state.configure(text=tr('done') if done else tr('not done'), fg=DONE if done else FAILED)
        if text:
            self.note.configure(text=text)
        self.canvas.update_idletasks()
        top, bottom = (v * self.canvas.bbox('all')[3] for v in self.canvas.yview())
        place = line.winfo_y() + (line.master.master.winfo_y() if state is None else 0)
        if not top <= place <= bottom - line.winfo_height():
            self.canvas.yview_moveto(max(0, place - 40) / max(1, self.canvas.bbox('all')[3]))

        def off():
            if line.winfo_exists():
                for widget in parts:
                    widget.configure(bg=usual_color)
                if state is not None:
                    state.configure(text=usual, fg=MUTED)
        self.root.after(LIT_MS, off)

    def flash(self, identifier):
        """At the top of the conversation for one second: the volume bar, the sound outputs with the one in use, or a full list of pictures."""
        if self.flashed is not None:
            self.root.after_cancel(self.flash_end)
            self.flashed.destroy()
        box = self.flashed = tk.Frame(self.root, bg=PANEL, highlightbackground='#a5b4fc', highlightthickness=1, padx=12, pady=8)
        try:
            if identifier == 'screen.full':
                pictures = len(self.app.image_input.images)
                tk.Label(box, text=f"{tr('List full')}  {pictures} / {pictures}", bg=PANEL, fg=FAILED, font=('Segoe UI', 13, 'bold'), anchor='w').pack(fill='x')
                bar = tk.Canvas(box, width=240, height=12, bg=FIELD, highlightthickness=0)
                bar.create_rectangle(0, 0, 240, 12, fill=FAILED, width=0)
                bar.pack(pady=(4, 2))
            elif identifier == 'voice.set':
                percent = self.voice_percent
                tk.Label(box, text=f"{tr('Voice of Mio')}  {percent} %", bg=PANEL, fg=FG, font=('Segoe UI', 13, 'bold'), anchor='w').pack(fill='x')
                bar = tk.Canvas(box, width=240, height=12, bg=FIELD, highlightthickness=0)
                bar.create_rectangle(0, 0, round(240 * min(percent, 100) / 100), 12, fill='#a5b4fc', width=0)
                bar.pack(pady=(4, 2))
            elif identifier.startswith('volume.'):
                percent, off = pc_commands.volume('read')[1], identifier == 'volume.off'
                tk.Label(box, text=tr('Sound off') if off else f"{tr('Volume')}  {percent} %", bg=PANEL, fg=FAILED if off else FG,
                         font=('Segoe UI', 13, 'bold'), anchor='w').pack(fill='x')
                bar = tk.Canvas(box, width=240, height=12, bg=FIELD, highlightthickness=0)
                bar.create_rectangle(0, 0, round(240 * percent / 100), 12, fill='#64748b' if off else '#4ade80', width=0)
                bar.pack(pady=(4, 2))
            else:
                chosen = identifier.partition(':')[2]
                tk.Label(box, text=tr('Sound output'), bg=PANEL, fg='#fcd34d', font=('Segoe UI', 9, 'bold'), anchor='w').pack(fill='x')
                for item in self.commands.config['outputs']:
                    used = item['target'] == chosen
                    tk.Label(box, text=('●  ' if used else '○  ') + item['spoken'] + '   ' + item['name'][:26], bg='#1f6b52' if used else PANEL, fg=FG if used else MUTED,
                             font=('Segoe UI', 10, 'bold' if used else 'normal'), anchor='w', padx=4).pack(fill='x')
        except OSError:
            pass
        box.place(in_=self.chat, relx=0.5, y=self.below_commands(), anchor='n')
        box.lift()

        def close():
            box.destroy()
            if self.flashed is box:
                self.flashed = None
        self.flash_end = self.root.after(FLASH_MS, close)

    def command_line(self, event):
        """A command said: shown at the top of the conversation from its first word, gone 2 s after it is done. Never in the chat."""
        key, stage = event['key'], str(event.get('stage', ''))
        if self.said is None or not self.said.winfo_exists():
            self.said, self.said_lines = tk.Frame(self.root, bg=PANEL, highlightbackground='#a5b4fc', highlightthickness=1, padx=12, pady=6), {}
        # The chat at its smallest, whatever the zoom: window minimum less what is around the chat, as measured now.
        width = self.root.minsize()[0] - (self.root.winfo_width() - self.chat.winfo_width())
        line = self.said_lines.get(key)
        if line is None:
            line = self.said_lines[key] = [tk.Label(self.said, bg=PANEL, font=('Segoe UI', 12, 'bold'), anchor='w', justify='left'), None]
            line[0].pack(fill='x')
        if line[1] is not None:
            self.root.after_cancel(line[1])
            line[1] = None
        # What is said is the user's own text: never translated; Mio's refusal is.
        text = tr(str(event.get('text', ''))) if stage == 'COMMAND REFUSED' else str(event.get('text', ''))
        name = tr(str((event.get('names') or ['Command'])[0]))
        line[0].configure(text=name + tr(': ') + text, fg=ENDED.get(stage, FG), wraplength=max(1, width - 2 * (int(self.said.cget('padx')) + int(self.said.cget('highlightthickness')))))  # its own margins, measured
        if stage in ENDED:
            line[1] = self.root.after(COMMAND_MS, lambda: self.drop_line(key))
        self.said.place(in_=self.chat, relx=0.5, y=12, anchor='n', width=width)
        self.said.lift()
        self.move_flash()

    def drop_line(self, key):
        """The line of a command goes: done 2 s ago, or it was a sentence after all."""
        line = self.said_lines.pop(key, None)
        if line is None:
            return
        if line[1] is not None:
            self.root.after_cancel(line[1])
        line[0].destroy()
        if not self.said_lines and self.said is not None:
            self.said.destroy()
            self.said = None
        self.move_flash()

    def confirm(self, event):
        """A volume above 85 (value), or shutting Mio down (no value): done only after Yes (said or clicked), cancelled by No."""
        if self.asking is not None and self.asking.winfo_exists():
            self.asking.destroy()
        self.asking = None
        if not event.get('open'):
            return self.move_flash()
        width = self.root.minsize()[0] - (self.root.winfo_width() - self.chat.winfo_width())  # the chat at its smallest
        box = self.asking = tk.Frame(self.root, bg=PANEL, highlightbackground=FAILED, highlightthickness=2, padx=12, pady=8)
        tk.Label(box, text=tr('Shut Mio down?') if event.get('value') is None else tr('The requested volume is {value}, are you sure?').format(value=event['value']), bg=PANEL, fg=FG,
                 font=('Segoe UI', 12, 'bold'), anchor='w', justify='left', wraplength=max(1, width - 2 * 14)).pack(fill='x')
        buttons = tk.Frame(box, bg=PANEL)
        buttons.pack(fill='x', pady=(6, 0))
        self.button(buttons, 'OK', lambda: self.answer(True), bg='#166534').pack(side='left')
        self.button(buttons, tr('No'), lambda: self.answer(False), bg='#7f2d3f').pack(side='left', padx=6)
        box.place(in_=self.chat, relx=0.5, y=self.below_commands(), anchor='n', width=width)
        box.lift()

    def ask_cold_stop(self):
        """« shut down » heard before Mio is started: the same question."""
        self.end_cold_question()
        pc_commands.CONFIRMING = True
        self.cold_question = self.root.after(COLD_ANSWER_MS, self.end_cold_question)
        self.confirm({'open': True})

    def end_cold_question(self):
        if self.cold_question is not None:
            self.root.after_cancel(self.cold_question)
            self.cold_question = None
            pc_commands.CONFIRMING = False
            self.confirm({'open': False})

    def answer(self, yes):
        if self.cold_question is not None:
            self.end_cold_question()
            if yes:
                self.result({'id': 'mio.stop', 'done': True})
            return
        process = self.app.process
        if process and process.poll() is None and not self.app.reloading_main:
            try:
                process.stdin.write(json.dumps({'action': 'command_confirm', 'yes': yes, 'token': self.app.token}) + '\n')
                process.stdin.flush()
            except (OSError, ValueError):
                pass

    def below_commands(self):
        """The sound panel goes under the commands being shown."""
        if self.said is None or not self.said.winfo_exists():
            return 12
        self.said.update_idletasks()
        return 12 + self.said.winfo_reqheight() + 6

    def move_flash(self):
        if self.asking is not None and self.asking.winfo_exists():
            self.asking.place_configure(y=self.below_commands())
        if self.flashed is not None and self.flashed.winfo_exists():
            self.flashed.place_configure(y=self.below_commands() + (self.asking.winfo_reqheight() + 6 if self.asking is not None and self.asking.winfo_exists() else 0))

    def not_heard(self, phrases):
        self.unknown = list(phrases)
        if self.shown and self.rows:
            self.list()

    # ---------- changes ----------
    def save(self, config):
        """Written only when every sentence is usable, then Mio and Vosk take it at once."""
        pc_commands.validate(config, mio_sentences())
        write(pc_commands.CONFIG, config)
        self.commands = pc_commands.Commands()
        self.tell_mio()
        self.app.show_start_help() if self.app.command_groups is None else self.app.show_commands(self.app.command_groups)

    def tell_open(self):
        """Its titles are commands only while the list is open: here and in Mio."""
        pc_commands.PANEL_OPEN = self.shown
        process = self.app.process
        if process and process.poll() is None and not self.app.reloading_main:
            try:
                process.stdin.write(json.dumps({'action': 'commands_panel', 'open': self.shown, 'token': self.app.token}) + '\n')
                process.stdin.flush()
            except (OSError, ValueError):
                pass

    def follow_language(self):
        """The interface has just changed language: the original sentences, the numbers and Vosk follow."""
        pc_commands.follow_language()
        self.commands = pc_commands.Commands()
        if self.app.busy:  # Vosk changes its model with Mio only
            self.app.reload_pending = True
        else:
            self.app.cold.stop()
            self.root.after(500, self.app.listen_before_start)

    def tell_mio(self):
        process = self.app.process
        if process and process.poll() is None and not self.app.reloading_main:
            try:
                process.stdin.write(json.dumps({'action': 'pc_commands_changed', 'token': self.app.token}) + '\n')
                process.stdin.flush()
            except (OSError, ValueError):
                pass  # Mio is stopping: the list is read at her next start
        elif not self.app.busy:
            self.app.cold.stop()  # the new list is read at once
            self.root.after(500, self.app.listen_before_start)

    def switch(self):
        try:
            self.save({**self.commands.config, 'enabled': not self.commands.config['enabled']})
        except (OSError, ValueError) as error:
            self.note.configure(text=tr(str(error)), fg=FAILED)
            return
        self.list()

    def edit(self):
        config = json.loads(json.dumps(self.commands.config))
        self.draw_edit(config)

    def choose_application(self, config):
        """Every application of the Start menu of Windows: nobody has to find its program file."""
        bar, area, bottom = self.page('Choose an application')
        names, targets = {item['name'] for item in config['apps']}, {item['target'].casefold() for item in config['apps']}
        known = [(name.replace(':', ' '), apps.FOLDER + identifier) for name, identifier in apps.installed(fresh=True)]
        known = [one for one in known if one[0] not in names and one[1].casefold() not in targets]
        shown = []
        tk.Label(area, text='Search: type a few letters of its name', bg=PANEL, fg=MUTED, font=FONT, anchor='w').pack(fill='x', pady=(4, 0))
        search = tk.Entry(area, bg=FIELD, fg=FG, insertbackground=FG, relief='flat', font=FONT)
        search.pack(fill='x', padx=(0, 6), pady=4)
        found = tk.Listbox(area, bg=FIELD, fg=FG, selectbackground='#315f50', selectforeground='#ffffff', highlightthickness=0, relief='flat',
                           activestyle='none', font=FONT, height=18, exportselection=False)
        found.pack(fill='both', expand=True, padx=(0, 6))

        def refresh(_event=None):
            words = pc_commands.normalize(search.get()).split()
            shown[:] = [one for one in known if all(word in pc_commands.normalize(one[0]) for word in words)]
            found.delete(0, 'end')
            found.insert('end', *(name for name, _target in shown))
            if shown:
                found.selection_set(0)

        def take(name, target):
            config['apps'].append({'name': name, 'target': target, 'spoken': pc_commands.spoken(name) or name})
            self.draw_edit(config)

        def add(_event=None):
            if found.curselection():
                take(*shown[found.curselection()[0]])

        def other():  # a program that is not in the Start menu
            path = filedialog.askopenfilename(parent=self.root, title=tr('Choose a program or a shortcut'), filetypes=[(tr('Programs'), '*.exe *.lnk')])
            if path:
                take(Path(path).stem, str(Path(path)))
        search.bind('<KeyRelease>', refresh)
        search.bind('<Return>', add)
        found.bind('<Double-Button-1>', add)
        self.button(bottom, 'Add', add, bg='#166534').pack(side='left')
        self.button(bottom, 'Cancel', lambda: self.draw_edit(config)).pack(side='left', padx=4)
        self.button(bottom, 'Other program…', other).pack(side='right')
        refresh()
        self.finish()
        found.bind('<MouseWheel>', lambda event: found.yview_scroll(-3 if event.delta > 0 else 3, 'units') or 'break')
        search.focus_set()

    def draw_edit(self, config):
        bar, area, bottom = self.page('Edit the commands')
        fields, words = [], {}

        def keep():
            for item, field in fields:
                item['spoken'] = field.get().strip()
            for action, field in words.items():
                config['sentences'][action] = [p.strip() for p in field.get().split('/') if p.strip()]

        def entry(parent, value):
            field = tk.Entry(parent, bg=FIELD, fg=FG, insertbackground=FG, relief='flat', font=FONT)
            field.insert(0, value)
            return field

        def remove(key, item):
            keep()
            config[key].remove(item)
            self.draw_edit(config)

        def add(key):
            if key == 'apps':
                keep()
                return self.choose_application(config)
            path = filedialog.askdirectory(parent=self.root, title=tr('Choose a folder'))
            if path:
                keep()
                name = Path(path).name or path
                config[key].append({'name': name, 'target': str(Path(path)), 'spoken': pc_commands.spoken(name) or name})
                self.draw_edit(config)

        for key, title, more in (('apps', 'My applications', '+ Application'), ('folders', 'My folders', '+ Folder'), ('outputs', 'My sound outputs', ''), ('groups', 'Titles of this list', '')):
            self.heading(area, title)
            for item in config[key]:
                line = tk.Frame(area, bg=PANEL)
                line.pack(fill='x', pady=1)
                tk.Label(line, text=item['name'], bg=PANEL, fg=FG, font=FONT, width=13, anchor='w').pack(side='left')
                if more:
                    self.button(line, '×', lambda key=key, item=item: remove(key, item), bg=PANEL, fg=FAILED).pack(side='right', padx=(2, 4))
                field = entry(line, item['spoken'])
                field.pack(side='left', fill='x', expand=True)
                fields.append((item, field))
                if key == 'apps' and pc_commands.not_installed(item):
                    tk.Label(area, text='not installed on this PC', bg=PANEL, fg=FAILED, font=('Segoe UI', 8), anchor='w').pack(fill='x', padx=(4, 0))
            if more:
                self.button(area, more, lambda key=key: add(key)).pack(anchor='w', pady=2)
        self.heading(area, 'What I say')
        tk.Label(area, text='Write the words you want to say. For several ways, put / between them. Leave the words between { } as they are.', bg=PANEL, fg=MUTED,
                 font=('Segoe UI', 8), anchor='w', justify='left', wraplength=max(200, self.width - 50)).pack(fill='x')
        for action, (group, does, word) in pc_commands.ACTIONS.items():
            tk.Label(area, text=does, bg=PANEL, fg=MUTED, font=('Segoe UI', 8), anchor='w', justify='left', wraplength=max(200, self.width - 50)).pack(fill='x', pady=(3, 0))
            words[action] = entry(area, ' / '.join(config['sentences'][action]))
            words[action].pack(fill='x', padx=(0, 6))
        problem = tk.Label(bottom, text='', bg='#7f1d1d', fg='#ffffff', font=('Segoe UI', 10, 'bold'), anchor='w', justify='left', padx=8, pady=6, wraplength=max(200, self.width - 46))

        def said_twice(error):
            """Both commands are named, and their fields turn red."""
            ids = [use[0] for use in error.uses if use[0]]
            same = len(ids) == 2 and len({one.partition(':')[0] for one in ids}) == 1
            wrong = []
            for one in ids:
                action, _, name = one.partition(':')
                items = [field for item, field in fields if name in (item['name'], item['target']) or name.startswith(item['name'] + ':')]
                wrong += items if items and (same or action == 'panel.group') else [words[action]]
            for field in wrong:
                field.configure(bg='#7f1d1d')
            area.update_idletasks()
            top = min(field.winfo_rooty() for field in wrong) - area.winfo_rooty()
            self.canvas.yview_moveto(max(0, top - 60) / max(1, area.winfo_height()))
            uses = ['•  ' + (name + ' : ' if name else '') + tr(does if one else 'A sentence of Mio’s own (stop, wake-up, sleep, Gemini, GPT…)') for one, name, does in error.uses]
            return '\n'.join([tr(f'NOT SAVED: “{error.phrase}” is said for two commands'), *uses, tr('Change one of the fields in red, then save again.')])

        def done():
            keep()
            for field in [field for _item, field in fields] + list(words.values()):
                field.configure(bg=FIELD)
            try:
                self.save(config)
            except (OSError, ValueError) as error:
                problem.pack(side='top', fill='x', pady=(0, 6), before=bottom.winfo_children()[1])
                problem.configure(text=said_twice(error) if isinstance(error, pc_commands.SaidTwice) else tr('NOT SAVED: ' + str(error)))
                return
            self.list()

        def original():
            fresh = pc_commands.original()
            keep()
            self.draw_edit({**config, 'sentences': fresh['sentences']})
        self.button(bottom, 'Save', done, bg='#166534').pack(side='left')
        self.button(bottom, 'Cancel', self.list).pack(side='left', padx=4)
        self.button(bottom, 'Original sentences', original).pack(side='right')
        self.finish()
