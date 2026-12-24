"""Mio desktop entry point: configure first, start services on demand."""
import os
import ctypes
import sys
import subprocess
import threading
import time
import tkinter as tk
from tkinter import messagebox
import uuid
import json
from ui_interaction import install, attach
from settings_store import ROOT, APPLICATION, read, write

os.environ['MIO_BACKGROUND_START'] = '1'
sys.path.insert(0, str(ROOT / 'MainApp'))
sys.path.append(str(ROOT / 'LM Studio'))  # response_language: LLM page reply settings
from chat_base import ChatWindow, StatusText, BG, FG
from i18n import switch_tree, tr, translate_tree
from customization import Customization
from runtime import Runtime, service_settings
from typed_chat import registered_authors
from identity_settings import display_name


class MioApp(ChatWindow):
    def __init__(self):
        self.manager = None
        self.busy = False
        self.stopping = False
        self.reload_requested = False
        self.closing = False
        self.editor = None
        self.reloading_main = False
        super().__init__(auto_start=False)
        sys.path.insert(0, str(ROOT / 'MemoireVectorielle'))
        from startup_context import prepare
        prepare()
        self.root.iconbitmap(default=str(ROOT / 'interface/assets/mio-cat-icon.ico'))
        self.session_tokens = {self.token}
        install(self.root)
        composer = tk.LabelFrame(self.root, text=' Type your message ', bg=BG, fg='#aaa3c4',
                                 font=('Segoe UI', 9, 'bold'), padx=4, pady=2,
                                 borderwidth=0, relief='flat', highlightbackground='#68627f', highlightcolor='#68627f', highlightthickness=1)
        author_bar = tk.Frame(composer, bg=BG)
        tk.Label(author_bar, text='Type your message', bg=BG, fg='#aaa3c4',
                 font=('Segoe UI', 9, 'bold')).pack(side='left', padx=(0, 8))
        self.author_options = tk.Frame(author_bar, bg=BG)
        self.author_options.pack(side='left', anchor='s')
        composer.configure(text='', labelwidget=author_bar)
        self.selected_author = tk.StringVar(master=self.root)
        self.author_buttons = {}
        self.refresh_authors()
        composer.pack(side='bottom', fill='x', before=self.command_frame, padx=8, pady=4)
        self.command_frame.pack_forget()
        composer.pack_forget()
        # Reserve both bottom panels before the expanding chat receives space.
        self.command_frame.pack(side='bottom', fill='x', before=self.chat, padx=8, pady=(0, 3))
        composer.pack(side='bottom', fill='x', before=self.chat, padx=8, pady=4)
        input_frame = tk.Frame(composer, bg='#182233')
        input_frame.pack(side='left', fill='both', expand=True)
        scrollbar = tk.Scrollbar(input_frame, orient='vertical')
        scrollbar.pack(side='right', fill='y')
        self.draft = tk.Text(input_frame, height=3, wrap='word', font=('Segoe UI', 11),
                             undo=True, bg='#182233', fg=FG, insertbackground=FG,
                             selectbackground='#335b85', selectforeground='#ffffff',
                             relief='flat', padx=8, pady=5, yscrollcommand=scrollbar.set)
        self.draft.pack(side='left', fill='both', expand=True)
        scrollbar.configure(command=self.draft.yview)
        # A slim upward arrowhead, with a muted blue rather than white.
        self.send_arrow = tk.PhotoImage(master=self.root, width=28, height=28)
        for row in range(4, 23):
            half_width = int((row - 4) * 0.52)
            self.send_arrow.put('#819cbd', to=(14-half_width, row, 15+half_width, row+1))
        for row in range(16, 23):
            half_width = int((row - 16) * 0.52)
            self.send_arrow.put('#223954', to=(14-half_width, row, 15+half_width, row+1))
        send_button = tk.Button(input_frame, text='Send', image=self.send_arrow,
                                compound='top', command=self.send_text,
                                bg='#223954', fg='#819cbd', activebackground='#2c4360', activeforeground='#9aaec9',
                                relief='flat', font=('Segoe UI', 9, 'bold'), cursor='hand2', padx=6, pady=0, borderwidth=0, highlightthickness=0)
        def paint_chat_bottom():
            enabled = self.display_settings['force_chat_bottom']
            bottom_choice.configure(bg='#315f50' if enabled else '#263449',
                                    fg='#b5f4cf' if enabled else '#a9b7ca',
                                    activebackground='#315f50' if enabled else '#33465e',
                                    activeforeground='#b5f4cf' if enabled else '#dbe7f5')
        def choose_chat_bottom():
            self.display_settings['force_chat_bottom'] = not self.display_settings['force_chat_bottom']
            paint_chat_bottom()
            self.save_display_settings()
            self.render()
        bottom_choice = tk.Button(self.root, text='Auto-scroll', command=choose_chat_bottom,
                                  font=('Segoe UI', 6, 'bold'), relief='flat',
                                  borderwidth=0, highlightthickness=0, padx=6, pady=0,
                                  cursor='hand2')
        paint_chat_bottom()
        sleep_button = tk.Button(self.root, text='SLEEP', command=self.request_sleep,
                                 font=('Segoe UI', 6, 'bold'), relief='flat',
                                 borderwidth=0, highlightthickness=0, padx=4, pady=0,
                                 bg='#263449', fg='#a9b7ca', activebackground='#33465e',
                                 activeforeground='#dbe7f5', cursor='hand2')
        commands_button = tk.Button(self.root, text='★ COMMANDS', command=lambda: self.commands_panel.toggle(),
                                    font=('Segoe UI', 6, 'bold'), relief='flat',
                                    borderwidth=0, highlightthickness=0, padx=4, pady=0,
                                    bg='#263449', fg='#fcd34d', activebackground='#33465e',
                                    activeforeground='#fde68a', cursor='hand2')
        def position_send(event=None):
            send_button.place(relx=1.0, rely=1.0, anchor='se',
                              x=-scrollbar.winfo_reqwidth()-6, y=-1)
            bottom_choice.place(in_=input_frame, relx=1.0, y=-3, anchor='se',
                                x=-scrollbar.winfo_reqwidth()-6)
            bottom_choice.lift()
            sleep_button.place(in_=input_frame, relx=1.0, y=-3, anchor='se',
                               x=-scrollbar.winfo_reqwidth()-6-bottom_choice.winfo_reqwidth()-4)
            sleep_button.lift()
            # A narrow window keeps the star alone: the names and « Image » on the left stay readable.
            others = bottom_choice.winfo_reqwidth() + sleep_button.winfo_reqwidth() + scrollbar.winfo_reqwidth() + 30
            room = input_frame.winfo_width() - author_bar.winfo_reqwidth() - others
            commands_button.configure(text=tr('★ COMMANDS'))
            if input_frame.winfo_width() > 1 and room < commands_button.winfo_reqwidth():
                commands_button.configure(text='★')
            commands_button.place(in_=input_frame, relx=1.0, y=-3, anchor='se',
                                  x=-scrollbar.winfo_reqwidth()-6-bottom_choice.winfo_reqwidth()-4-sleep_button.winfo_reqwidth()-4)
            commands_button.lift()
            self.draft.tag_configure('send_clearance', rmargin=send_button.winfo_reqwidth()+16)
        input_frame.bind('<Configure>', position_send)
        def reserve_send_space(event=None):
            if self.draft.edit_modified():
                self.draft.tag_add('send_clearance', '1.0', 'end')
                self.draft.edit_modified(False)
        self.draft.bind('<<Modified>>', reserve_send_space)
        position_send()
        self.position_draft_buttons = position_send

        self.draft.bind('<Return>', lambda event: self.send_text())
        self.draft.bind('<KP_Enter>', lambda event: self.send_text())
        self.draft.bind('<Control-Return>', lambda event: self.send_text())
        def newline(event):
            self.draft.insert('insert', '\n')
            return 'break'
        self.draft.bind('<Shift-Return>', newline)
        self.draft.bind('<Shift-KP_Enter>', newline)
        attach(self.root)
        from image_input import ImageInput
        self.image_input = ImageInput(self, author_bar)
        self.draft_tip = tk.Button(author_bar, text='Image ⓘ', relief='flat',
                                  command=lambda: self.show_info('Images in the chat',
                                      'To show Mio a picture:\n• copy a picture, then press Ctrl+V in the message box;\n• or drop a picture file on the message box.\n\n'
                                      'Three pictures at most per message, 8 MB each.\n\n'
                                      'To remove a picture, right click it, then “Delete picture”. “Remove ×” removes them all. Erasing the text does not remove the pictures.\n\n'
                                      'Mio sees a picture only with its message. She then keeps a short description of it, so you can still talk about it afterwards.\n\n'
                                      'The pictures of the chat are erased at 6 a.m., or when you close Mio.'),
                                  bg=BG, fg='#9ca3af', font=('Segoe UI', 8), cursor='hand2')
        self.draft_tip.pack(side='left', padx=4)
        from app_version import chat_title
        self.root.title(chat_title())
        self.root.attributes('-topmost', True)
        self.root.bind('<FocusIn>', self.settings_in_front, add='+')
        self.status.master.destroy()
        header = tk.Frame(self.root, bg=BG, highlightbackground='#68627f',
                          highlightcolor='#68627f', highlightthickness=0, padx=4, pady=1)
        header.pack(fill='x', before=self.chat, padx=10, pady=2)
        header.columnconfigure(0, weight=1)
        status_group = tk.Frame(header, bg=BG)
        status_group.grid(row=0, column=0, sticky='new')
        status_group.columnconfigure(0, weight=1)  # the line of text takes the free width
        self.status = StatusText(status_group, bg=BG, fg='#a5b4fc', anchor='w', pady=0, borderwidth=0, highlightthickness=0, font=('Segoe UI', 13, 'bold'))
        self.status.grid(row=0, column=0, sticky='w')
        self.child_status = StatusText(status_group, bg=BG, fg='#fcd34d', anchor='w', pady=0, borderwidth=0, highlightthickness=0, font=('Segoe UI', 9, 'bold'))
        self.child_status.grid(row=1, column=0, sticky='w')
        self.detail = StatusText(status_group, bg=BG, fg='#cbd5e1', anchor='w',
                               font=('Segoe UI', 8), width=1, height=1, wraplength=0)
        self.detail.grid(row=2, column=0, sticky='ew')
        self.detail.configure(text='')
        self.customize_button = tk.Button(header, text='Customize', command=self.customize,
                                         bg='#334155', fg=FG, relief='flat', padx=5, font=('Segoe UI', 9))
        self.customize_button.grid(row=0, column=2, padx=3, sticky='n')
        self.start_button = tk.Button(header, text='Start', command=self.start_services,
                                     bg='#166534', fg=FG, relief='flat', padx=5, font=('Segoe UI', 9))
        self.start_button.grid(row=0, column=3, padx=3, sticky='n')
        tk.Button(header, text='Logs', command=self.show_logs, bg='#263449', fg=FG,
                  relief='flat', padx=5, font=('Segoe UI', 9)).grid(row=0, column=4, padx=(3, 0), sticky='n')
        services = tk.Menubutton(header, text='Services ▾', bg='#263449', fg=FG,
                                relief='flat', padx=5, font=('Segoe UI', 9))
        services.grid(row=0, column=5, padx=(3, 0), sticky='n')
        menu = tk.Menu(services, tearoff=False)
        services.configure(menu=menu)
        menu.add_command(label=tr('Language model / change model'), command=self.local_engine_settings)
        self.online_flags = {}
        menu.add_separator()
        for provider, label in (('gpt', 'GPT enabled'), ('gemini', 'Gemini enabled')):
            value = tk.BooleanVar(master=self.root, value=False)
            self.online_flags[provider] = value
            menu.add_checkbutton(label=tr(label), variable=value,
                                 command=lambda provider=provider: self.toggle_online(provider))
        # Screenshots sent to GPT / Gemini: same switch as "Send screenshots" on their LLM page (off by default).
        self.image_flags = {}
        menu.add_separator()
        for provider, label in (('gpt', 'GPT images enabled'), ('gemini', 'Gemini images enabled')):
            value = tk.BooleanVar(master=self.root, value=False)
            self.image_flags[provider] = value
            menu.add_checkbutton(label=tr(label), variable=value,
                                 command=lambda provider=provider: self.toggle_online(provider, 'images_enabled'))
        # Mio's own online engine (ChatGPT plan, Gemini, OpenAI, other server): same setting as
        # "Send images to this engine" on her LLM page (llm.json online_images); greyed with LM Studio.
        self.services_menu = menu
        self.mio_images = tk.BooleanVar(master=self.root, value=False)
        menu.add_checkbutton(label=tr('Mio images enabled (online engine)'), variable=self.mio_images, command=self.toggle_mio_images)
        self.mio_images_index = menu.index('end')
        menu.configure(postcommand=self.refresh_online_flags)  # up to date each time the menu opens
        self.refresh_online_flags()
        opacity = tk.Frame(header, bg=BG)
        opacity.grid(row=0, column=1, padx=(4, 3), sticky='n')
        self.transparency_label = StatusText(opacity, bg=BG, fg=FG, pady=0, font=('Segoe UI', 8))
        self.transparency_label.pack()
        def update_transparency(value):
            self.transparency_label.configure(text=f'Transparency {int(float(value))}%')
            self.set_transparency(value)
        scale = tk.Scale(opacity, from_=0, to=60, orient='horizontal', length=90, showvalue=False, width=10,
                         bg=BG, fg=FG, highlightthickness=0, troughcolor='#263449',
                         font=('Segoe UI', 8), command=update_transparency)
        scale.pack()
        self.transparency_label.configure(text=f"Transparency {int(self.display_settings['transparency_percent'])}%")
        scale.set(self.display_settings['transparency_percent'])
        self.command_frame.configure(text=' Controls ', fg='#aaa3c4', borderwidth=0, relief='flat', padx=4, pady=2, highlightbackground='#68627f', highlightcolor='#68627f', highlightthickness=1)
        self.chat.frame.configure(bg=BG, padx=4, pady=2, highlightbackground='#68627f',
                                  highlightcolor='#68627f', highlightthickness=1)
        # One continuous outer frame surrounds history and composer.
        self.chat.frame.configure(highlightthickness=0)
        composer.configure(highlightthickness=0)
        for bar in (self.chat.vbar, self.command_help.vbar, scrollbar):
            bar.configure(width=16, borderwidth=0, highlightthickness=0)
        self.command_groups = None  # the configured commands, once Mio has sent them
        self.show_start_help()
        self.command_help.pack_configure(fill='both', expand=True)
        self.status.configure(text='READY TO CONFIGURE', font=('Segoe UI', 13, 'bold'))
        self.child_status.configure(text='[NORMAL]')
        # Only the message row receives additional vertical space.
        self.detail.configure(height=1)
        translate_tree(self.root)  # before the sizes are measured
        self.root.update_idletasks()
        header_height = header.winfo_reqheight()
        # Match the fixed height of the Controls panel below.
        composer_height = self.command_frame.winfo_reqheight()
        controls_height = round(composer_height * 4 / 3)
        minimum_width = header.winfo_reqwidth() + 20  # the buttons decide: the window may be as narrow as them
        for panel in (header, self.chat, composer, self.command_frame, self.context_status_row):
            panel.pack_forget()
        header.configure(height=header_height)
        header.grid_propagate(False)
        composer.configure(height=composer_height)
        composer.pack_propagate(False)
        self.command_frame.configure(height=controls_height)
        self.command_frame.pack_propagate(False)
        self.root.columnconfigure(0, weight=1)
        for row in (0, 2, 3, 4):
            self.root.rowconfigure(row, weight=0)
        self.root.rowconfigure(1, weight=1, minsize=80)
        header.grid(row=0, column=0, sticky='ew', padx=8, pady=(2, 2))
        conversation_outline = tk.Frame(
            self.root, bg=BG, highlightbackground='#68627f',
            highlightcolor='#68627f', highlightthickness=1, borderwidth=0)
        conversation_outline.grid(row=1, column=0, rowspan=2,
                                  sticky='nsew', padx=8, pady=(0, 2))
        conversation_outline.lower()
        self.chat.grid(row=1, column=0, sticky='nsew', padx=9, pady=(1, 0))
        composer.grid(row=2, column=0, sticky='ew', padx=9, pady=(0, 3))
        self.command_frame.grid(row=3, column=0, sticky='ew', padx=8, pady=(0, 3))
        self.context_status_row.grid(row=4, column=0, sticky='ew', padx=8, pady=(0, 3))
        self.minimum_height = (header_height + composer_height + controls_height + 97
                               + self.context_status_row.winfo_reqheight() + 3)
        self.root.minsize(minimum_width, self.minimum_height)
        self.header = header
        self.add_voice_volume(header, opacity, scale, header_height)
        from commands_panel import CommandsPanel
        self.commands_panel = CommandsPanel(self)
        from cold_listener import ColdListener
        self.cold = ColdListener(self.events, lambda: self.commands_panel.commands.config['enabled'])
        self.root.after(1000, self.listen_before_start)
        from window_place import WindowPlace
        self.window_place = WindowPlace(self.root)
        self.window_place.restore()

    def panel_sentences(self):
        """How to open, reduce and close the list of PC commands, with the words the user chose."""
        from commands_panel import pc_commands
        sentences = pc_commands.load()['sentences']
        return {'label': 'PC commands', 'phrases': [pc_commands.spoken(sentences[key][0]) for key in ('panel.open', 'panel.favorites', 'panel.close')],
                'action': 'The list of everything you can say.'}

    def show_commands(self, groups):
        """The panel of PC commands comes first: always visible at the bottom of the chat."""
        super().show_commands([self.panel_sentences(), *groups])
        self.command_groups = groups

    def show_start_help(self):
        super().show_commands([self.panel_sentences()])
        self.command_groups = None
        self.command_help.configure(state='normal')
        self.command_help.insert('end', '\n')
        self.command_help.insert('end', tr('Customization: prompts, replies, commands and installation.\n'
                                           'Start: load services after saving your settings.'))
        self.command_help.configure(state='disabled')

    def listen_before_start(self):
        """Voice start: the microphone is only used here while Mio is not running."""
        if not self.busy and not self.closing and not self.reload_requested:
            self.cold.start()

    def language_changed(self, old, code):
        """Language chosen in Customize: this window follows at once. Messages already in the chat stay as written."""
        switch_tree(self.root, old, code, skip=self.editor)
        self.commands_panel.follow_language()
        if self.command_groups is None:
            self.show_start_help()
        else:
            self.show_commands(self.command_groups)
        if self.commands_panel.shown:
            self.commands_panel.list()
        self.root.update_idletasks()
        # The bar keeps its height; its buttons may need more width in the other language.
        width = 28
        for widget in self.header.grid_slaves(row=0):
            space = widget.grid_info().get('padx', 0)
            width += widget.winfo_reqwidth() + (sum(space) if isinstance(space, tuple) else 2 * int(space))
        self.root.minsize(width, self.minimum_height)
        self.position_draft_buttons()

    def add_voice_volume(self, header, opacity, transparency, header_height):
        """Mio's own volume, apart from the Windows one, on one line under the top buttons. Placed over the free space of the
        bar, whose height is already fixed: it never makes the bar taller."""
        from output_volume import MAXIMUM, NORMAL, clamp
        line = tk.Frame(header, bg=BG)
        font = ('Segoe UI', 8)
        percent = clamp(self.display_settings.get('voice_volume_percent', NORMAL))
        tk.Label(line, text='Vol −', bg=BG, fg=FG, padx=0, pady=0, borderwidth=0, font=font).pack(side='left')
        shown = tk.Label(line, text=f'{percent}%', bg=BG, fg=FG, padx=0, pady=0, borderwidth=0, width=5, anchor='e', font=font)
        shown.pack(side='right')
        tk.Label(line, text='Vol +', bg=BG, fg=FG, pady=0, borderwidth=0, font=font).pack(side='right')
        scale = tk.Scale(line, from_=0, to=MAXIMUM, orient='horizontal', showvalue=False, width=10, bg=BG, fg=FG,
                         borderwidth=1, highlightthickness=0, troughcolor='#263449', font=font)
        scale.set(percent)
        scale.pack(side='left', fill='x', expand=True, padx=4)

        def changed(value):
            value = int(float(value))
            if value == self.display_settings.get('voice_volume_percent'):
                return
            shown.configure(text=f'{value}%')
            self.set_voice_volume(value)
        scale.configure(command=changed)

        def said(value):  # « volume mio 55 »: the slider moves as if it had been dragged
            scale.set(value)
            changed(value)
        self.voice_volume_to = said
        line.update_idletasks()
        height = line.winfo_reqheight()
        top_row = [widget for widget in header.grid_slaves(row=0) if int(widget.grid_info()['column']) > 0]

        def align(_event=None):
            """Same left edge as the transparency slider, same right edge as the last button: real positions,
            read again whenever the bar or a button moves (window size, zoom, text of a button)."""
            left = opacity.winfo_x() + transparency.winfo_x()
            right = max(widget.winfo_x() + widget.winfo_width() for widget in top_row)
            if right - left > 100:  # not laid out yet: the next change of size places it
                line.place(x=left, y=min(opacity.winfo_reqheight() + 2, header_height - height - 1),
                           width=right - left, height=height, bordermode='outside')
        for widget in (header, transparency, *top_row):
            widget.bind('<Configure>', align, add='+')
        header.after_idle(align)

    def show_info(self, title, text):
        messagebox.showinfo(tr(title), tr(text), parent=self.root)

    def set_voice_volume(self, percent):
        """Heard at once, even during a sentence; saved with the other chat display settings."""
        self.display_settings['voice_volume_percent'] = percent
        if self.opacity_save is not None:
            self.root.after_cancel(self.opacity_save)
        self.opacity_save = self.root.after(500, self.save_display_settings)
        if self.process and self.process.poll() is None and not self.reloading_main:
            try:
                self.process.stdin.write(json.dumps({'action': 'voice_volume', 'percent': percent, 'token': self.token}) + '\n')
                self.process.stdin.flush()
            except (OSError, ValueError):
                pass  # Mio is stopping: the saved volume applies at her next start

    def settings_in_front(self, _event=None):
        """A click in the chat never hides the settings; reduce or move them to see what is behind."""
        windows = [self.editor, *self.root.winfo_children(), *(self.editor.winfo_children() if self.editor and self.editor.winfo_exists() else ())]
        for window in windows:
            if window is not None and window.winfo_exists() and (window is self.editor or getattr(window, 'mio_quick_setup', False)) \
                    and window.state() != 'iconic':
                window.lift()

    def customize(self):
        if self.busy and (self.stopping or self.process is None):
            return
        if self.editor and self.editor.winfo_exists():
            # A retained settings window may predate a save from another window.
            # Refresh only clean forms; never discard an unfinished user edit.
            if self.editor.path and not self.editor.changed() and self.editor.memory_panel is None:
                self.editor.load(self.editor.index)
            self.editor.deiconify()
            self.editor.lift()
            return
        self.editor = Customization(self.root, self.settings_saved, self.reload_services, self.restart_modules,
                                    self.language_changed)

    def local_engine_settings(self):
        self.open_settings_page('LLM', 'llm.json')

    def open_settings_page(self, section, name, tries=120):
        """Open Customize at one page (file name, its folder, or 'personality'); waits for a stop in progress."""
        if (self.stopping or self.busy and self.process is None) and tries:
            self.root.after(500, lambda: self.open_settings_page(section, name, tries - 1))
            return
        self.customize()
        if not (self.editor and self.editor.winfo_exists()):
            return
        from settings_store import catalog
        folder = 'prompt' if name == 'personality' else name
        for index, (_title, path) in enumerate(catalog(section)):
            if path.name == name or path.parent.name == folder:
                self.editor.open_page(section, index)
                return

    def explain_failure(self, reason):
        """Never a failed start without its reason: plain cause, exact detail, and the page to correct it."""
        from startup_help import report
        self.root.after(200, lambda: report(self.root, reason, self.open_settings_page))

    def restart_modules(self):
        if self.stopping or self.reloading_main:
            return
        if self.editor and self.editor.winfo_exists():
            self.editor.destroy()
        if self.manager and self.process and self.process.poll() is None:
            self.reload_requested = True
            self.show_transition('RELOAD')
            self.stop_services()
        else:
            self.start_services()

    def settings_saved(self):
        self.detail.configure(text='Settings saved — apply with Reload')
        if self.editor and self.editor.winfo_exists() and self.editor.path and self.editor.path.name != 'llm.json':
            self.reload_pending = True  # another page than Mio's engine: Reload must restart Mio, not only switch engine
        self.refresh_authors()
        self.refresh_online_flags()
        self.notify_provider_flags()

    def refresh_online_flags(self):
        if getattr(self, 'mio_images_index', None) is not None:
            try:
                llm = read(ROOT / 'settings/components/llm.json')
            except (OSError, ValueError):
                llm = {}
            online = llm.get('engine', 'lmstudio') != 'lmstudio'
            self.mio_images.set(online and llm.get('online_images') is True)
            self.services_menu.entryconfigure(self.mio_images_index, state='normal' if online else 'disabled')
        for key, flags in (('enabled', self.online_flags), ('images_enabled', getattr(self, 'image_flags', {}))):
            for provider, value in flags.items():
                try:
                    value.set(read(ROOT / 'settings/online' / (provider + '.json')).get(key) is True)
                except (OSError, ValueError):
                    value.set(False)

    def notify_provider_flags(self):
        if self.process and self.process.poll() is None and not self.reloading_main:
            try:
                self.process.stdin.write(json.dumps({'action': 'provider_flags', 'token': self.token}) + '\n')
                self.process.stdin.flush()
            except (OSError, ValueError):
                self.error('Provider setting saved. Reload Mio to apply it to the running engine.')

    def toggle_online(self, provider, key='enabled'):
        try:
            if self.editor and self.editor.winfo_exists():
                raise ValueError('Close Customize before changing service switches here.')
            path = ROOT / 'settings/online' / (provider + '.json')
            config = read(path)
            config[key] = (self.online_flags if key == 'enabled' else self.image_flags)[provider].get()
            write(path, config)
            if key == 'enabled':
                self.notify_provider_flags()  # images are read at each message: nothing to reload
        except (OSError, ValueError) as error:
            self.refresh_online_flags()
            self.error(str(error))

    def toggle_mio_images(self):
        """Services menu: images for Mio's online engine (read at each message: nothing to reload)."""
        try:
            if self.editor and self.editor.winfo_exists():
                raise ValueError('Close Customize before changing service switches here.')
            path = ROOT / 'settings/components/llm.json'
            config = read(path)
            config['online_images'] = bool(self.mio_images.get())
            write(path, config)
        except (OSError, ValueError) as error:
            self.refresh_online_flags()
            self.error(str(error))

    def refresh_authors(self):
        for button in self.author_options.winfo_children():
            button.destroy()
        self.author_buttons.clear()
        try:
            authors = registered_authors()
        except (OSError, ValueError, TypeError) as error:
            self.selected_author.set('')
            self.error('Could not load registered authors: ' + str(error))
            return
        names = [author['name'] for author in authors]
        if self.selected_author.get() not in names:
            self.selected_author.set(names[0] if names else '')
        for name in names:
            button = tk.Button(self.author_options, text=display_name(name),
                               command=lambda value=name: self.select_author(value),
                               font=('Segoe UI', 6, 'bold'), relief='flat',
                               borderwidth=0, highlightthickness=0, padx=6, pady=0,
                               cursor='hand2')
            button.pack(side='left', anchor='s', padx=(0, 4))
            self.author_buttons[name] = button
        self.select_author(self.selected_author.get())

    def select_author(self, name):
        self.selected_author.set(name)
        for value, button in self.author_buttons.items():
            selected = value == name
            button.configure(bg='#315f50' if selected else '#263449',
                             fg='#b5f4cf' if selected else '#a9b7ca',
                             activebackground='#315f50' if selected else '#33465e',
                             activeforeground='#b5f4cf' if selected else '#dbe7f5')

    def request_sleep(self):
        if self.reloading_main or not self.process or self.process.poll() is not None:
            return
        try:
            self.process.stdin.write(json.dumps({'action': 'sleep', 'token': self.token}) + '\n')
            self.process.stdin.flush()
        except (OSError, ValueError) as error:
            self.error(str(error))

    def say_in_draft(self, what, words=None):
        """The panel's message box commands (write, clear, send): the message box by voice, with the pictures already there."""
        if what == 'send':
            self.send_text()
        elif what == 'clear':  # the pictures stay (image_input.KEEP_PICTURES)
            self.draft.delete('1.0', 'end')
        elif not words:  # « zone de texte », clicked or typed
            self.draft.focus_set()
        else:
            before = self.draft.get('1.0', 'end-1c')
            self.draft.insert('end-1c', (' ' if before and not before[-1].isspace() else '') + words)
            self.draft.see('end')

    def dictation(self, stage, words):
        """« zone de texte »: the box comes in front and stays green while it waits and writes; the words said replace each other."""
        for first, last in reversed(list(zip(*[iter(self.draft.tag_ranges('dictated'))] * 2))):
            self.draft.delete(first, last)
        if stage == 'open':
            if self.root.state() == 'iconic':
                self.root.deiconify()
            self.root.lift()
            self.draft.focus_set()
            self.draft.configure(bg='#1d3a2e')
        if words.strip():
            before = self.draft.get('1.0', 'end-1c')
            self.draft.insert('end-1c', (' ' if before and not before[-1].isspace() else '') + words.strip(), 'dictated')
            self.draft.see('end')
        if stage == 'end':
            self.draft.tag_remove('dictated', '1.0', 'end')
            self.draft.configure(bg='#182233')

    def send_text(self):
        text = self.draft.get('1.0', 'end-1c').strip()
        if not text and not self.image_input.images:
            return 'break'
        if self.reloading_main or not self.process or self.process.poll() is not None:
            self.error('Start Mio before sending a message.')
            return 'break'
        author = self.selected_author.get()
        if author not in self.author_buttons:
            self.error('Choose a registered author before sending a message.')
            return 'break'
        message_id = 'typed-' + uuid.uuid4().hex
        try:
            images = self.image_input.paths(message_id)
            self.process.stdin.write(json.dumps({'action': 'text', 'text': text,
                                                'images': images,
                                                'author': author, 'id': message_id,
                                                'token': self.token}) + '\n')
            self.process.stdin.flush()
            # Show the user's message immediately; the engine uses this same key.
            super().receive({'kind': 'message', 'key': 'user-' + message_id,
                             'text': text, 'names': [author], 'stage': 'FINAL TEXT', 'images': images,
                             'generation': self.generation, 'mio': False})
            self.draft.delete('1.0', 'end')
            self.image_input.clear()
        except (OSError, ValueError) as error:
            self.error(str(error))
        return 'break'

    def apply_module_windows(self, show=None):
        for name, module in [('Agent DVR', 'agent_dvr_window'), ('MicroBoost', 'microboost_window'), ('Insta360', 'insta360_window')]:
            try:
                __import__(module).apply(show)
            except Exception as error:
                messagebox.showerror(name, tr(str(error)), parent=self.root)

    def show_transition(self, state):
        self.transition_state = state
        colors = {'LOADING': '#60a5fa', 'RELOAD': '#c084fc', 'SHUT DOWN': '#fb923c', 'ERROR': '#f87171'}
        self.child_status.configure(text='[' + state + ']', fg=colors.get(state, '#fbbf24'))
        self.detail.configure(text='')

    def switch_engine_live(self, load_modules, load_connections):
        """Only Mio's engine changed, between online engines with nothing to start (Gemini, OpenAI, Claude,
        OpenRouter, other server; from the ChatGPT plan too): no service restarts, Mio uses the new engine
        from the next turn and Settings closes, back to the chat. LM Studio and the ChatGPT plan bridge keep the full reload."""
        if not self.manager or getattr(self, 'reload_pending', False):
            return False
        old, new = self.manager.connections, load_connections()
        if old == new or {key for key in set(old) | set(new) if old.get(key) != new.get(key)} != {'llm'}:
            return False
        if (old['llm'].get('engine', 'lmstudio') == 'lmstudio'
                or new['llm'].get('engine', 'lmstudio') in ('lmstudio', 'chatgpt_plan')):
            return False
        if (self.manager.modules != load_modules(ROOT) or self.manager.config != read(APPLICATION)
                or self.manager.service_config != service_settings()):
            return False
        running = self.process and self.process.poll() is None
        if running:
            try:
                self.process.stdin.write(json.dumps({'action': 'switch_engine', 'token': self.token}) + '\n')
                self.process.stdin.flush()
            except (OSError, ValueError):
                return False  # Mio did not get it: full reload instead
        self.manager.connections = new
        said = 'Engine switched live: ' + str(new['llm'].get('model', '')) if running else 'Settings saved. Press Start when ready.'
        self.detail.configure(text=said)
        from log_policy import audit
        audit('Save + Reload: ' + said)
        if self.editor and self.editor.winfo_exists():
            self.editor.destroy()  # back to the chat, as after a reload
        return True

    def not_reloaded(self, reason):
        """Save + Reload that does not restart Mio: said in Settings, in the chat window and in the log, never silent."""
        from log_policy import audit
        audit('Save + Reload without a reload: ' + reason)
        self.detail.configure(text=reason)
        if self.editor and self.editor.winfo_exists():
            self.editor.set_status(tr(reason))

    def reload_services(self):
        try:
            self.apply_module_windows(False)
        except Exception as error:
            messagebox.showerror('Mio', tr(str(error)), parent=self.root)
            return
        if self.stopping or self.reloading_main:
            return self.not_reloaded('Saved. Mio is already stopping or reloading: wait a moment, then Save + Reload again.')
        from module_settings import load_modules
        from component_connections import load_connections
        if self.switch_engine_live(load_modules, load_connections):
            return
        if self.manager and (self.manager.modules != load_modules(ROOT)
                             or self.manager.connections != load_connections()
                             or self.manager.config != read(APPLICATION)
                             or self.manager.service_config != service_settings()):
            self.restart_modules()
            return
        if not self.process or self.process.poll() is not None:
            return self.not_reloaded('Settings saved. Press Start when ready.')
        self.reloading_main = True
        self.show_transition('RELOAD')
        self.shutdown_requested = True
        self.customize_button.configure(state='disabled')
        if self.editor and self.editor.winfo_exists():
            self.editor.destroy()
        process = self.process
        def restart():
            try:
                process.stdin.write(json.dumps({'action': 'reload', 'token': self.token}) + '\n')
                process.stdin.flush()
                process.wait(timeout=45)
                self.events.put({'kind': 'main_stopped_for_reload'})
            except Exception:  # too long to stop: ended, the reload goes on
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'], capture_output=True,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                self.events.put({'kind': 'main_stopped_for_reload'})
        threading.Thread(target=restart, daemon=True, name='Mio-Reload').start()

    def controls(self, busy):
        self.busy = busy
        self.start_button.configure(state='disabled' if busy else 'normal')
        self.customize_button.configure(state='disabled' if busy else 'normal')

    def start_services(self):
        if self.busy:
            return
        if self.editor and self.editor.winfo_exists():
            if not self.editor.leave():
                return
            self.editor.destroy()
        from config_check import confirm_start
        if not confirm_start(self.root, self.open_settings_page):
            return
        self.controls(True)
        self.show_transition('RELOAD' if getattr(self, 'transition_state', '') == 'RELOAD' else 'LOADING')
        self.shutdown_requested = False
        self.generation = -1
        self.messages.clear()
        self.render()
        self.token = uuid.uuid4().hex
        self.session_tokens.add(self.token)
        self.manager = Runtime(self.events)
        self.status.configure(text='LOADING…')
        threading.Thread(target=self.manager.start, daemon=True, name='Mio-Start').start()


    def start(self):
        # Called only after the service loader reports success on the UI queue.
        self.cold.stop()  # the microphone goes to Mio
        self.commands_panel.end_cold_question()
        self.reload_pending = False
        env = self.manager.environment()
        # The inherited reader uses the same event protocol; choose the configured Python.
        config = read(APPLICATION)
        self.process = subprocess.Popen(
            [str(self.manager.resolve(config['python'])), '-u', str(ROOT / 'MainApp/mio_main_app.py')],
            cwd=ROOT / 'MainApp', env=dict(env, MIO_UI_TOKEN=self.token),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            encoding='utf-8', errors='replace', bufsize=1,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.manager.adopt(self.process)
        threading.Thread(target=self.read_output, daemon=True, name='Mio-Chat-Logs').start()
        self.detail.configure(text='')

    def stop_services(self):
        if self.stopping:
            return
        if not self.manager or not self.busy:
            if self.closing:
                self.root.destroy()
            return
        self.customize_button.configure(state='disabled')
        self.stopping = True
        self.start_button.configure(state='disabled')
        self.shutdown_requested = True
        self.manager.cancel.set()
        self.show_transition('RELOAD' if self.reload_requested else 'SHUT DOWN')
        # During loading its worker performs cleanup, avoiding concurrent spawn/stop.
        if self.process is not None or self.manager.finished.is_set():
            def stop():
                try:
                    self.manager.stop()
                    self.events.put({'kind': 'stopped'})
                except Exception as error:
                    self.events.put({'kind': 'stop_failed', 'text': str(error)})
            threading.Thread(target=stop, daemon=True, name='Mio-Stop').start()

    def receive(self, event):
        kind = event.get('kind')
        if kind == 'memory_debug':
            if event.get('token') == self.token:
                from memory_activity import update
                update(self.memory_activity,event)
                window = getattr(self, 'memory_debug_window', None)
                if window is not None and window.winfo_exists():
                    window.append(event)
            return
        if kind in ('cold_ready', 'cold_failed', 'cold_command'):
            if self.process is not None:  # said just before Mio took the microphone
                return
            if kind != 'cold_command' and self.busy:
                return
            if kind == 'cold_ready':
                self.detail.configure(text='Microphone open: say the start keyword.')
            elif kind == 'cold_failed':
                self.detail.configure(text='No voice start: the microphone did not open.')
            else:
                found = self.commands_panel.commands.match(event.get('command', ''))
                if found and found[0] == 'mio.stop':
                    self.commands_panel.ask_cold_stop()
                elif found and found[0].startswith('confirm.'):
                    self.commands_panel.answer(found[0] == 'confirm.yes')
                elif found:
                    self.commands_panel.end_cold_question()
                    self.commands_panel.result({'id': found[0], 'done': True, 'text': ''})
            return
        if kind == 'screenshot':
            self.image_input.taken(event)
            return
        if kind == 'dictation':
            if event.get('token', self.token) == self.token:
                self.dictation(event['stage'], event.get('text', ''))
            return
        if kind == 'command_confirm':
            if event.get('token', self.token) == self.token:
                self.commands_panel.confirm(event)
            return
        if kind in ('pc_command', 'pc_phrases'):
            if event.get('token', self.token) == self.token:
                if kind == 'pc_command':
                    self.commands_panel.result(event)
                else:
                    self.commands_panel.not_heard(event.get('unknown', []))
            return
        if kind == 'retain_service':
            if event.get('token') in self.session_tokens:
                self.manager.retain_service(event['pid'])
            return
        if kind == 'main_stopped_for_reload':
            self.reloading_main = False
            if self.closing or self.stopping:
                return
            self.generation = -1
            self.token = uuid.uuid4().hex
            self.session_tokens.add(self.token)
            self.shutdown_requested = False
            try:
                self.start()
            except Exception as error:
                self.error(str(error))
                self.customize_button.configure(state='normal')
            return
        if kind == 'loading':
            self.log_lines.put_nowait(event['text'] + '\n')
        elif kind == 'services_ready':
            if self.manager.cancel.is_set():
                def cancel_ready():
                    self.manager.stop()
                    self.events.put({'kind': 'stopped'})
                threading.Thread(target=cancel_ready, daemon=True).start()
                return
            try:
                self.start()
                self.apply_module_windows()
            except Exception as error:
                self.error(str(error))
                # A failed Popen may not have assigned self.process.
                def cleanup():
                    self.manager.stop()
                    self.events.put({'kind': 'stopped'})
                threading.Thread(target=cleanup, daemon=True).start()
        elif kind in ('startup_failed', 'stopped'):
            from memory_activity import stopped
            stopped(self.memory_activity)
            self.stopping = False
            self.process = None
            self.controls(False)
            self.shutdown_requested = False
            self.status.configure(text='READY TO CONFIGURE')
            if not self.reload_requested:
                self.transition_state = None
                self.child_status.configure(text='[STOPPED]', fg='#94a3b8')
            self.detail.configure(text='')
            if event.get('text'):
                self.error(event['text'])
                if kind == 'startup_failed' and not self.closing:
                    self.explain_failure(event['text'])
            if self.closing:
                self.root.destroy()
            elif kind == 'stopped' and self.reload_requested:
                self.reload_requested = False
                self.start_services()
            else:
                self.reload_requested = False
                self.listen_before_start()
        elif kind == 'stop_failed':
            self.stopping = False
            self.reload_requested = False
            self.closing = False
            self.shutdown_requested = False
            engine_alive = self.process is not None and self.process.poll() is None
            self.controls(engine_alive)
            self.customize_button.configure(state='normal')
            self.transition_state = None
            self.status.configure(text='SHUTDOWN INCOMPLETE', fg='#f87171')
            self.child_status.configure(text='[ENGINE RUNNING]' if engine_alive else '[ENGINE STOPPED]', fg='#f87171')
            self.detail.configure(text=event['text'])
            self.error(event['text'])
        elif kind == 'exit':
            if self.process is not None and event.get('pid') == self.process.pid and not self.shutdown_requested:
                if event.get('code'):
                    from startup_help import engine_reason
                    self.error('The Mio engine stopped. Check the logs.')
                    self.explain_failure(engine_reason('Code ' + str(event['code'])))
                self.stop_services()
        elif not self.shutdown_requested:
            if event.get('token') and event['token'] != self.token:
                return
            super().receive(event)
            if kind == 'error' and event.get('persistent_alert'):
                messagebox.showerror(tr('Mio — voice capture stopped'), tr(event.get('text', '')), parent=self.root)
            if kind == 'state' and event.get('ready') and self.busy:
                self.customize_button.configure(state='normal')
                self.commands_panel.tell_open()  # Mio starts with the list closed

    def error(self, text):
        if getattr(self, 'transition_state', None):
            self.show_transition('ERROR')
        super().receive({'kind': 'error', 'key': uuid.uuid4().hex, 'text': text, 'interface': True})

    def show_logs(self):
        # Include the startup/service logs when the dialogue engine could not start.
        from tkinter import ttk
        if not getattr(self, 'log_folder_button', None):
            self.log_folder_button = ttk.Button(self.logs, text=tr('Open service logs'),
                command=lambda: os.startfile(str(ROOT / 'logs')))
            self.log_folder_button.pack(fill='x')
        from log_policy import detailed
        if detailed() and not getattr(self, 'extraction_logs_button', None):
            self.extraction_logs_button = ttk.Button(self.logs, text=tr('Memory extraction logs'), command=self.show_memory_debug)
            self.extraction_logs_button.pack(fill='x')
        (ROOT / 'logs').mkdir(parents=True, exist_ok=True)
        super().show_logs()

    def show_memory_debug(self):
        window = getattr(self, 'memory_debug_window', None)
        if window is not None and window.winfo_exists():
            window.lift()
            return
        from memory_debug_window import MemoryDebugWindow
        self.memory_debug_window = MemoryDebugWindow(self.root)
        def release():
            self.memory_debug_window = None
        self.memory_debug_window.on_close = release

    FORCE_CLICKS = 3          # clicks on the cross ...
    FORCE_WINDOW_SECONDS = 5  # ... within this time force the shutdown
    FORCE_EXIT_SECONDS = 8    # a forced shutdown ends the interface after this delay at the latest

    def close(self):
        # Several clicks on the cross: the normal shutdown is stuck or waiting; force it.
        now = time.monotonic()
        self.close_clicks = [t for t in getattr(self, 'close_clicks', []) if now - t < self.FORCE_WINDOW_SECONDS] + [now]
        if len(self.close_clicks) >= self.FORCE_CLICKS:
            self.force_close()
            return
        if len(self.close_clicks) == 2:
            self.detail.configure(text='Click the cross once more to force closing.')
        if self.editor and self.editor.winfo_exists():
            if not self.editor.leave():
                return
            self.editor.destroy()
        self.closing = True
        self.cold.close()
        self.reload_requested = False
        if self.manager is not None:
            self.manager.closing = True
        if self.busy:
            self.stop_services()
        else:
            if self.manager is not None:
                self.manager.close_lm_studio()  # left open after a failed start
            self.root.destroy()

    def force_close(self):
        """Forced shutdown: unsaved settings are dropped, services are asked to stop, then the interface exits
        even if a stop step hangs (services started by this window end with it)."""
        if getattr(self, 'forcing', False):
            return
        self.forcing = True
        try:
            self.detail.configure(text='Forced shutdown…')
            sys.stderr.write('Interface: forced shutdown requested from the window cross.\n')
        except Exception:
            pass
        def stop_then_exit():
            try:
                if self.manager is not None and self.busy:
                    self.manager.closing = True
                    self.manager.cancel.set()
                    self.manager.stop()
            except Exception:
                pass
            finally:
                os._exit(0)
        threading.Thread(target=stop_then_exit, daemon=True, name='Mio-Force-Close').start()
        threading.Timer(self.FORCE_EXIT_SECONDS, lambda: os._exit(0)).start()


if __name__ == '__main__':
    # Only one controller per installation can own this project's settings/session.
    import hashlib
    mutex = None
    if os.name == 'nt':
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        api.CreateMutexW.restype = ctypes.c_void_p
        api.CloseHandle.argtypes = [ctypes.c_void_p]
        name = 'Local\\MioInterface-' + hashlib.sha256(str(ROOT).casefold().encode()).hexdigest()[:20]
        mutex = api.CreateMutexW(None, False, name)
        if not mutex:
            raise ctypes.WinError(ctypes.get_last_error())
        if ctypes.get_last_error() == 183:
            root = tk.Tk()
            root.withdraw()
            messagebox.showinfo('Mio', tr('This Mio interface is already open.'), parent=root)
            root.destroy()
            api.CloseHandle(mutex)
            sys.exit(0)
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('Mio.ChatApp')
        app = MioApp()
        # Errors raised inside buttons and timers would otherwise vanish (no console): write them to
        # logs/interface-errors.log and show a short line in the chat window.
        import traceback
        def report_error(kind, value, trace):
            with open(ROOT / 'logs' / 'interface-errors.log', 'a', encoding='utf-8') as log:
                log.write('\n=== ' + time.strftime('%Y-%m-%d %H:%M:%S') + ' ===\n')
                traceback.print_exception(kind, value, trace, file=log)
            try:
                app.detail.configure(text=tr('Interface error: ' + str(value)[:120] + ' (details in logs/interface-errors.log)'))
            except Exception:
                pass
        app.root.report_callback_exception = report_error
        # Freeze detector: if the window stops answering for 8 s, the stack of every thread is written to
        # logs/interface-freeze.log, so a blocked interface can be diagnosed instead of guessed.
        import faulthandler
        heartbeat = [time.monotonic()]
        def beat():
            heartbeat[0] = time.monotonic()
            app.root.after(1000, beat)
        def watch():
            reported = False
            while True:
                time.sleep(2)
                stalled = time.monotonic() - heartbeat[0] > 8
                if stalled and not reported:
                    with open(ROOT / 'logs' / 'interface-freeze.log', 'a', encoding='utf-8') as log:
                        log.write('\n=== Interface not responding since 8 s: ' + time.strftime('%Y-%m-%d %H:%M:%S') + ' ===\n')
                        log.flush()
                        faulthandler.dump_traceback(file=log, all_threads=True)
                reported = stalled
        app.root.after(1000, beat)
        threading.Thread(target=watch, daemon=True, name='Mio-Freeze-Watch').start()
        # First start of the interface: Quick setup opens once by itself (then only from its button).
        from quick_setup import first_run_pending, mark_first_run_done, open_quick_setup
        if first_run_pending():
            def first_run():
                mark_first_run_done()
                open_quick_setup(app.root)
            app.root.after(800, first_run)
        app.root.mainloop()
    finally:
        if mutex:
            api.CloseHandle(mutex)
