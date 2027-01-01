"""A form editor for the actual settings consumed by Mio."""
import copy
import json
import tkinter as tk
from tkinter import ttk, messagebox
from tkinter.scrolledtext import ScrolledText
from settings_store import catalog, read, validate, write, display_label
import explanations
from settings_pages import SECTIONS
from ui_interaction import attach
from settings_colors import apply_colors
from i18n import tr  # interface language (Settings › General › Language)
from anchored_section_menu import AnchoredSectionMenu


def write_original(root, path):
    """Replace the unreadable files of a page by the original ones; the damaged ones go to settings/.backups."""
    import shutil
    from datetime import datetime
    from settings_pages import VIEWS
    from simple_fields import default_file
    folder = root / 'settings/.backups' / datetime.now().strftime('%Y%m%d_%H%M%S')
    sources = {source for _label, source, _selector in VIEWS[path.resolve()]} if path.resolve() in VIEWS else {path}
    for source in sources:
        try:
            read(source)
        except (OSError, ValueError):
            if source.is_file():
                target = folder / source.resolve().relative_to(root.resolve())
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
            shutil.copy2(default_file(root, source), source)


class Customization(tk.Toplevel):
    def __init__(self, parent, on_saved, on_reload=None, on_restart=None, on_language=None):
        super().__init__(parent)
        self.title(tr('Mio — Customization'))
        self.geometry('980x700')
        self.attributes('-topmost', True)  # like the chat, which would cover it
        self.minsize(480, 400)  # small enough for a portrait (vertical) screen
        self.on_saved = on_saved
        self.on_reload = on_reload
        self.on_restart = on_restart
        self.on_language = on_language
        self.active_section = 'General'
        self.path = None
        self.original = None
        self.fields = []
        self.microphone_panel = None
        self.memory_panel = None
        self.replies = []  # sentences Mio says by herself, shown on the page they belong to
        self.entries = catalog('General')
        self.protocol('WM_DELETE_WINDOW', self.close)
        # Navigation: one tab per category; its pages unfold when the mouse hovers it.
        # The settings area below uses the whole window width.
        from hover_menu_bar import HoverMenuBar
        self.menu_bar = HoverMenuBar(self, SECTIONS, lambda section: [label for label, _ in catalog(section)], self.open_page)
        self.menu_bar.pack(fill='x', padx=10, pady=(8, 4))
        self.menu_bar.mark(self.active_section)
        self.language_selector()
        self.right = ttk.Frame(self, padding=(12, 0, 12, 0))
        self.right.pack(fill='both', expand=True)
        self.title_label = ttk.Label(self.right, font=('Segoe UI', 12, 'bold'), wraplength=900)
        self.title_label.pack(fill='x', pady=5)
        # Every page is edited field by field (lists and objects in editable boxes); no raw JSON switch.
        self.raw = tk.BooleanVar(value=False)
        viewport = ttk.Frame(self.right)
        viewport.pack(fill='both', expand=True)
        viewport.rowconfigure(0, weight=1)
        viewport.columnconfigure(0, weight=1)
        self.page_canvas = tk.Canvas(viewport, highlightthickness=0, yscrollincrement=24, xscrollincrement=24)
        self._mio_global_scroll = self.page_canvas
        page_vertical = ttk.Scrollbar(viewport, orient='vertical', command=self.page_canvas.yview)
        page_horizontal = ttk.Scrollbar(viewport, orient='horizontal', command=self.page_canvas.xview)
        self.page_canvas.configure(yscrollcommand=page_vertical.set, xscrollcommand=page_horizontal.set)
        self.page_canvas.grid(row=0, column=0, sticky='nsew')
        page_vertical.grid(row=0, column=1, sticky='ns')
        page_horizontal.grid(row=1, column=0, sticky='ew')
        self.area = ttk.Frame(self.page_canvas)
        self.area._mio_expand_fields = True
        self.page_window = self.page_canvas.create_window(0, 0, window=self.area, anchor='nw')
        self.page_canvas.bind('<Configure>', self.resize_page)
        self.area.bind('<Configure>', self.resize_page)
        bottom = ttk.Frame(self, padding=(10, 6, 10, 4))
        # Reserve the action bar before the expanding content gets any space.
        bottom.pack(side='bottom', fill='x', before=self.winfo_children()[0])
        self.status = ttk.Label(bottom, text='')
        self.context_label = ttk.Label(bottom, text='', wraplength=900)
        self.context_label.pack(side='top', fill='x', pady=4)
        self.save_button = ttk.Button(bottom, text='Save', command=self.save)
        self.save_button.pack(side='right', padx=5)
        self.save_reload_button = ttk.Button(bottom, text='Save + Reload', command=self.reload,
                                            state='normal' if on_reload else 'disabled')
        self.save_reload_button.pack(side='right', padx=5)
        ttk.Button(bottom, text='Close', command=self.close).pack(side='right')
        # Quick setup writes the same files as these pages: show the result by reopening Settings.
        ttk.Button(bottom, text='Quick setup…', command=self.quick_setup).pack(side='left')
        self.load(0)
        apply_colors(self)
        attach(self)
        self._context_timer = self.after(500, self.refresh_context_counter)
        self.bind('<Destroy>', self.cancel_context_counter, add='+')

    def cancel_context_counter(self, event):
        if event.widget is self and getattr(self, '_context_timer', None):
            self.after_cancel(self._context_timer)
            self._context_timer = None

    def refresh_context_counter(self):
        try:
            from context_counter import counter
            result = counter(self.path, self.value()) if self.path and self.memory_panel is None else None
            if result:
                used, maximum, explanation = result
                self.context_label.configure(text=tr(f'Text size: ≈ {used} tokens  |  Fixed maximum: {maximum} tokens'),
                                             foreground='#ff5555' if used > maximum else '#9ca3af')
            else:
                self.context_label.configure(text='')
        except (ValueError, TypeError, OSError, AttributeError):
            self.context_label.configure(text=tr('Counter unavailable: finish typing or fix the format.'))
        self._context_timer = self.after(500, self.refresh_context_counter)

    def fit_text_width(self):
        """Wrap every explanation at the visible width, so a narrow window needs no sideways scrolling."""
        available = max(240, self.page_canvas.winfo_width() - 40)
        narrow = self.page_canvas.winfo_width() < 640
        def visit(widget):
            for child in widget.winfo_children():
                if isinstance(child, (ttk.Label, tk.Label)):
                    wrap = int(str(child.cget('wraplength') or 0))
                    # Wrapped texts follow the width; long unwrapped labels start wrapping when too wide.
                    if (wrap > 0 or child.winfo_reqwidth() > available) and wrap != available:
                        child.configure(wraplength=available)
                elif isinstance(child, tk.Text) and int(child.cget('width')) > 1:
                    child.configure(width=1)  # text boxes stretch with their frame instead of 80 characters
                elif narrow and isinstance(child, ttk.Entry) and int(str(child.cget('width') or 20)) > 10:
                    child.configure(width=10)  # narrow window: entries in a row leave room for their buttons
                visit(child)
        visit(self.area)
        for label in filter(None, (getattr(self, 'title_label', None), getattr(self, 'context_label', None))):
            if int(str(label.cget('wraplength'))) != available:
                label.configure(wraplength=available)

    def resize_page(self, event=None):
        self.fit_text_width()
        # Plain-text prompts wrap inside the visible editor, not a wider canvas.
        prompt_page = self.path is not None and self.path.suffix == '.txt'
        width = self.page_canvas.winfo_width() if prompt_page else max(self.page_canvas.winfo_width(), self.area.winfo_reqwidth())
        # Let Tk propagate the entire form's requested height. Pinning the
        # embedded window height can leave newly built fields outside the
        # scroll region until the outer window is resized.
        if int(float(self.page_canvas.itemcget(self.page_window, 'width'))) != width:
            self.page_canvas.itemconfigure(self.page_window, width=width)
        bounds = self.page_canvas.bbox(self.page_window)
        height = max(self.page_canvas.winfo_height(), self.area.winfo_reqheight(), bounds[3] if bounds else 0)
        self.page_canvas.configure(scrollregion=(0, 0, width, height))

    def set_status(self, text):
        self.status.configure(text=text)
        if text:
            self.status.pack(side='top', fill='x', pady=(0, 4),
                             before=self.status.master.winfo_children()[1])
        else:
            self.status.pack_forget()

    def open_page(self, section, index):
        """Tab bar choice: open page ``index`` of ``section`` (asks to save pending changes first)."""
        if section == self.active_section and index == getattr(self, 'index', None):
            return
        if not self.leave():
            return
        if section != self.active_section:
            self.active_section = section
            self.entries = catalog(section)
            self.menu_bar.mark(section)
        self.load(index)
        attach(self)

    def language_selector(self):
        """Small language drop-down at the end of the menu line (globe symbol + selected language)."""
        from hover_menu_bar import BG, FG
        from i18n import LANGUAGES
        box = tk.Frame(self.menu_bar, bg=BG, padx=4, pady=4)
        tk.Label(box, text='🌐', bg=BG, fg=FG, font=('Segoe UI Emoji', 11)).pack(side='left', padx=(0, 3))
        self.language_choice = tk.StringVar(self)
        # Fixed width so the menu line never moves; a long language name may be cut at the end.
        menu = AnchoredSectionMenu(box, textvariable=self.language_choice, values=tuple(LANGUAGES), state='readonly', width=9)
        menu.entry.configure(font=('Segoe UI', 9))
        menu.arrow.configure(width=2)
        menu.pack(side='left')
        menu.bind('<<ComboboxSelected>>', lambda _event: self.switch_language(LANGUAGES[self.language_choice.get()]))
        self.menu_bar.add_extra('__language__', box)
        self.show_language()

    def show_language(self):
        from i18n import LANGUAGES, language
        self.language_choice.set(next(name for name, code in LANGUAGES.items() if code == language()))

    def switch_language(self, code):
        """Save the interface language (settings/components/language.json) and redraw Settings in it."""
        from i18n import language, catalog as translations, translate_tree
        from settings_store import ROOT
        old = language()
        if code == old or not self.leave():
            self.show_language()
            return
        path = ROOT / 'settings/components/language.json'
        value = read(path)
        value['interface_language'] = code
        write(path, value)
        from original_texts import follow_language
        follow_language(old, code)  # wake words, personalities...: those the user never changed
        if old != 'en':  # back to the English source texts first
            reverse = {translated: english for english, translated in translations(old).items()}
            def back(item):
                try:
                    if 'text' in item.keys() and str(item.cget('text')) in reverse:
                        item.configure(text=reverse[str(item.cget('text'))])
                except Exception:
                    pass
                for child in item.winfo_children():
                    back(child)
            back(self)
        translate_tree(self, code)
        self.title(tr('Mio — Customization'))
        self.show_language()
        self.entries = catalog(self.active_section)
        if getattr(self, 'index', None) is not None:
            self.load(self.index)
            attach(self)
        if self.on_language:  # the main window follows at once
            self.on_language(old, code)

    def reset_defaults(self):
        """Put the original values of this page in the form (Save keeps them)."""
        from simple_fields import default_value
        from settings_store import ROOT
        try:
            value = default_value(ROOT, self.path)
        except (OSError, ValueError) as error:
            self.set_status(str(error))
            return
        if not messagebox.askyesno(tr('Restore default settings'),
                                   tr('Warning: your current settings on this page will be replaced by the default settings '
                                      'when you save. This cannot be undone.\n\nRestore the default settings?'),
                                   icon='warning', default='no', parent=self):
            return
        from simple_fields import restored
        self.render(restored(self.path, self.original, value, self.active_section == 'Advanced'))
        for panel in self.replies:
            panel.restore()
        self.set_status(tr('Default settings shown. Save to apply them.'))

    def changed(self):
        if self.memory_panel is not None:
            return self.memory_panel.dirty()
        if self.path is None:
            return False  # no page open, or a damaged one
        link = getattr(self, 'memory_link', None)
        if link and link[2].get() != link[4]:
            return True
        if any(panel.dirty() for panel in self.replies):
            return True
        try:
            return self.value() != self.original
        except (ValueError, TypeError):
            return True

    def leave(self):
        if self.memory_panel is not None:
            return self.memory_panel.allow_leave()
        if self.path and self.changed():
            # Reduced or covered, the question would be invisible and the interface would look frozen.
            self.deiconify()
            self.lift()
            answer = messagebox.askyesnocancel(tr('Changes'), tr('Save changes to this section?'), parent=self)
            if answer is None:
                return False
            if answer and not self.save():
                return False
        return True

    def load(self, index):
        self.memory_link = None  # GPT/Gemini memory switch belongs to the page being left
        self.replies = []
        self.page_canvas.yview_moveto(0)
        self.page_canvas.xview_moveto(0)
        if self.memory_panel is not None:
            old_panel = self.memory_panel
            self.memory_panel = None
            old_panel.destroy()
            del old_panel
            import gc
            gc.collect()
        self.save_button.configure(state='normal')
        self.index = index
        if not self.entries:
            self.path = None
            self.original = None
            self.title_label.configure(text=self.active_section)
            for widget in self.area.winfo_children():
                widget.destroy()
            ttk.Label(self.area, text='This module has no editable configuration file yet. '
                      'Configure it in its own application.', wraplength=500).pack(padx=12, pady=12)
            apply_colors(self.area)
            return
        label, self.path = self.entries[index]
        if self.path.name == 'memory-browser.view':
            self.original = None
            self.raw.set(False)
            self.title_label.configure(text=tr(self.active_section) + '  ›  ' + tr(label))
            self.set_status('')
            for widget in self.area.winfo_children():
                widget.destroy()
            self.microphone_panel = None
            # Load editor code only for this page, without retaining it in sys.modules.
            import importlib.util
            from settings_store import ROOT
            spec = importlib.util.spec_from_file_location('mio_inline_memory_editor', ROOT / 'interface/memory_browser.py')
            editor_module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(editor_module)
            ttk.Label(self.area, text=explanations.page_text(self.path), wraplength=860, foreground='#475569',
                      justify='left').pack(fill='x', padx=8, pady=(4, 8))
            self.memory_panel = editor_module.MemoryBrowser(self.area, ROOT,
                on_dirty=lambda dirty: self.save_button.configure(state='normal' if dirty else 'disabled'))
            self.memory_panel.pack(fill='both', expand=True)
            self.button_guide()
            apply_colors(self.area)
            attach(self.area)
            return
        self.title_label.configure(text=tr(self.active_section) + '  ›  ' + tr(label))
        try:
            self.original = read(self.path)
        except (OSError, ValueError, KeyError, TypeError) as error:
            self.damaged_page(error)
            return
        self.set_status('')
        self.raw.set(False)
        self.render(copy.deepcopy(self.original))

    def damaged_page(self, error):
        """The file of this page cannot be read: say so plainly and offer its original values."""
        from settings_store import ROOT
        from simple_fields import can_restore
        self.memory_link, self.microphone_panel, self.original, self.template, self.fields = None, None, None, {}, []
        for widget in self.area.winfo_children():
            widget.destroy()
        ttk.Label(self.area, text='Configuration error', foreground='#ff5555', font=('Segoe UI', 12, 'bold')).pack(anchor='w', padx=12, pady=(12, 4))
        ttk.Label(self.area, text='The settings of this page are damaged and cannot be read.', wraplength=840,
                  justify='left').pack(fill='x', padx=12)
        ttk.Label(self.area, text=str(error), wraplength=840, foreground='#94a3b8', justify='left').pack(fill='x', padx=12, pady=4)
        path, index = self.path, self.index
        if can_restore(ROOT, path):
            def repair():
                write_original(ROOT, path)
                self.load(index)
            ttk.Button(self.area, text='Restore default settings', command=repair).pack(anchor='w', padx=12, pady=8)
        self.path = None  # nothing to save on a damaged page
        self.save_button.configure(state='disabled')
        apply_colors(self.area)

    def personality_choice(self):
        """Personality page: a plain list to pick which text to edit, above the text itself."""
        from settings_pages import personality_files
        from settings_store import ROOT
        files = personality_files(ROOT)
        titles = [title for title, _ in files]
        current = next((title for title, path in files if path == self.path), titles[0])
        row = ttk.Frame(self.area)
        row.pack(fill='x', padx=8, pady=(0, 6))
        ttk.Label(row, text='Personality to edit:', font=('Segoe UI', 11, 'bold')).pack(side='left')
        choice = tk.StringVar(self, value=current)
        box = AnchoredSectionMenu(row, textvariable=choice, values=titles, state='readonly', width=30)
        box.pack(side='left', padx=8)
        ttk.Label(self.area, text='Write in plain words how Mio should behave. Save keeps the text; '
                  'Save + Reload applies it to the conversation.', wraplength=860).pack(fill='x', padx=8, pady=(0, 6))

        def switch(_event=None):
            path = dict(files)[choice.get()]
            if path == self.path:
                return
            if not self.leave():  # unsaved changes: ask first, keep the current text if cancelled
                choice.set(current)
                return
            self.path = path
            self.original = read(path)
            self.render(self.original)
        box.bind('<<ComboboxSelected>>', switch)

    def child_mode_panel(self):
        """Child personality page: reply language of Child mode (MainApp/config/langues_reponse.json →
        child_reply_language), then the mode options."""
        self.languages_panel('child')
        self.mode_panel('child_mode')

    def languages_panel(self, role):
        """Languages of this profile, saved and restored with the page."""
        from languages_panel import LanguagesPanel
        panel = LanguagesPanel(self.area, role)
        panel.pack(fill='x', padx=8, pady=(0, 8))
        self.replies.append(panel)

    def mode_panel(self, mode):
        """Personality pages: options, people and outfit of their mode, saved at once in conditions_prompt.json
        (the page's own Save button only writes the personality text)."""
        from settings_store import ROOT
        from mode_panel import ModePanel
        path = ROOT / 'MainApp/config/conditions_prompt.json'

        def save(value):
            write(path, value)
            if mode == 'woman_mode' and self.path is not None and self.path.parent == ROOT / 'MainApp/prompt':
                from identity_settings import prompt_file
                self.path = self.path.with_name(prompt_file('Adult') + '.txt')  # the open text followed the renamed mode
        ModePanel(self.area, read(path), (mode,), on_change=save).pack(fill='x', padx=8, pady=(0, 8))

    def render(self, value):
        """The page itself, then the sentences Mio says in that situation, then what each button does."""
        self.replies = []
        self.render_page(value)
        from replies_panel import RepliesPanel, page_replies
        entries = page_replies(self.path) if self.active_section != 'Advanced' else ()
        if entries:
            self.replies.append(RepliesPanel(self.area, entries))
            self.replies[-1].pack(fill='x', padx=8, pady=(12, 0))
        self.button_guide()
        apply_colors(self.area)
        attach(self.area)

    def button_guide(self):
        box = ttk.LabelFrame(self.area, text='What the buttons do', padding=8)
        box.pack(fill='x', padx=8, pady=(16, 8))
        for name, text in explanations.buttons(self.path, self.active_section == 'Advanced', getattr(self, 'restorable', False)):
            ttk.Label(box, text=name + tr(': ') + text, wraplength=840, foreground='#94a3b8',
                      justify='left').pack(fill='x', pady=1)

    def render_page(self, value):
        for widget in self.area.winfo_children():
            widget.destroy()
        from simple_fields import can_restore
        from settings_store import ROOT
        self.restorable = can_restore(ROOT, self.path)
        if self.restorable:
            ttk.Button(self.area, text='Restore default settings', command=self.reset_defaults).pack(anchor='w', padx=8, pady=(4, 4))
        self.microphone_panel = None
        self.fields = []
        self.template = value
        kept_memory = self.memory_link[2].get() if getattr(self, 'memory_link', None) and self.memory_link[3] == self.path else None
        self.memory_link = None
        if self.path.stem == 'camera':
            from agent_dvr_window import panel
            panel(self.area)
        personality = self.path.parent.name == 'prompt' and self.path.parent.parent.name == 'MainApp'
        if personality:
            self.personality_choice()  # its own short, plain explanation replaces the technical help
            from context_counter import prompt_file
            if self.path.stem == prompt_file('Child'):
                self.child_mode_panel()
            elif self.path.stem == prompt_file('Adult'):
                ttk.Label(self.area, text='This second mode suits anyone: a partner, a friend, a grandparent, a guest… Choose its name, tick the person, then write how Mio should talk to them. The original text makes Mio kind and attentive with the main user’s wife; “Restore default settings” brings it back.',
                          wraplength=860, foreground='#94a3b8', justify='left').pack(fill='x', padx=8, pady=(0, 6))
                self.languages_panel('adult')
                self.mode_panel('woman_mode')
            elif self.path.stem != prompt_file('Common'):
                self.languages_panel('main')
        elif self.active_section == 'Advanced':
            # Expert pages: red warning, way back to the original values, then the detailed help.
            from simple_fields import ADVANCED_WARNING
            ttk.Label(self.area, text=ADVANCED_WARNING, wraplength=860, foreground='#ff5555',
                      font=('Segoe UI', 10, 'bold'), justify='left').pack(fill='x', padx=8, pady=(4, 2))
            ttk.Label(self.area, text=explanations.page_text(self.path, True), wraplength=860,
                      foreground='#475569', justify='left').pack(fill='x', padx=8, pady=(4, 8))
        else:
            ttk.Label(self.area, text=explanations.page_text(self.path), wraplength=860,
                      foreground='#475569', justify='left').pack(fill='x', padx=8, pady=(4, 8))
        if self.path.suffix != '.json' or self.raw.get():
            if self.path.parent.name == 'online' and self.path.stem in ('gpt', 'gemini'):
                value = {key: item for key, item in value.items() if key != 'enabled'}
            # Text pages (personality and other prompts) use a larger, easier-to-read font.
            from settings_pages import PRIMARY_MODE
            if personality and self.path.stem == PRIMARY_MODE:
                # Main profile: four guided sections (character, tone, limits, style), saved in the same file.
                from personality_sections import SectionsEditor
                self.text = SectionsEditor(self.area, value)
                self.text.pack(fill='both', expand=True, padx=8)
                apply_colors(self.area)
                attach(self.area)
                return
            self.text = ScrolledText(self.area, wrap='word', width=1, undo=True,
                                     font=('Segoe UI', 13 if self.path.suffix == '.txt' else 11))
            if personality:
                self.text._mio_min_height = 18  # roomy writing area for the personality texts
            self.text.pack(fill='both', expand=True)
            self.text.insert('1.0', json.dumps(value, ensure_ascii=False, indent=2) if self.path.suffix == '.json' else value)
            apply_colors(self.area)
            attach(self.area)
            return
        form = ttk.Frame(self.area, padding=8)
        form.pack(fill='both', expand=True)
        if self.path.stem == 'graphics-cards':
            from graphics_cards_panel import GraphicsCardsPanel
            GraphicsCardsPanel(form, value, self.fields).pack(fill='both', expand=True)
            return
        if self.path.name == 'stt_hallucinations.json':
            from stt_hallucinations_panel import HallucinationsPanel
            HallucinationsPanel(form, value, self.fields).pack(fill='both', expand=True)
            apply_colors(self.area)
            attach(self.area)
            return
        if self.path.name == 'conditions_prompt.json':
            from mode_panel import ModePanel
            panel = ModePanel(form, value, replies=True)
            panel.pack(fill='both', expand=True)
            self.replies.extend(panel.replies)
            self.fields.append(((), panel.value))
            apply_colors(self.area)
            attach(self.area)
            return
        if self.path.stem == 'people':
            from reglages_utilisateurs import PeoplePanel
            # Everyday page: names, texts, dates and voices only; the rest is in Advanced.
            PeoplePanel(form, value, self.fields).pack(fill='both', expand=True)
            apply_colors(self.area)
            attach(self.area)
            return
        if self.path.name == 'identity.json' and self.path.parent.name == 'components':
            from reglages_utilisateurs import IdentityPanel
            # The assistant's name is on General › People.
            IdentityPanel(form, value, self.fields, include_assistant=False).pack(fill='both', expand=True)
            apply_colors(self.area)
            attach(self.area)
            return
        if self.path.stem == 'camera':
            from simple_fields import FACE_WARNING
            ttk.Label(form, text=FACE_WARNING, wraplength=860, foreground='#ff5555',
                      font=('Segoe UI', 10, 'bold'), justify='left').pack(fill='x', pady=8)
        if self.path.name == 'insta360_window.json':
            ttk.Label(form, text='Insta360 Link Controller is optional external software, not installed by Mio. '
                      'Install it separately for an Insta360 camera. This setting lets Mio start it; '
                      'face recognition must also be enabled in General. '
                      'Mio expects the program in Program Files/Insta360 Link Controller. '
                      'With another camera, turn this off and set up the camera in your capture software. '
                      'Save stores it; the choice applies the next time the services start.',
                      wraplength=860).pack(fill='x', pady=8)
        if self.path.stem == 'voice-engine':
            from voice_engine_panel import VoiceEnginePanel
            panel = VoiceEnginePanel(form, value['Engine'], [], simple=True, speeds=value['Speed'])
            panel.pack(fill='both', expand=True)
            self.fields.append(((), lambda: {'Engine': panel.value(), 'Speed': panel.speed_values()}))
            return
        if self.path.name == 'voice_engine.json' and self.path.parent.name == 'components':
            from voice_engine_panel import VoiceEnginePanel
            VoiceEnginePanel(form, value, self.fields).pack(fill='both', expand=True)
            apply_colors(self.area)
            attach(self.area)
            return
        if self.path.name == 'llm.json' and self.path.parent.name == 'components':
            from local_engine_panel import LocalEnginePanel
            self.engine_panel = LocalEnginePanel(form, value, self.fields)
            self.engine_panel.pack(fill='both', expand=True)
            apply_colors(self.area)
            attach(self.area)
            return
        if self.path.name == 'rvc_voices.json':
            from rvc_voices_panel import RvcVoicesPanel
            voices = RvcVoicesPanel(form, value, self.fields)
            voices.pack(fill='both', expand=True)
            self.replies.append(voices)  # its pitches are saved with the page
            apply_colors(self.area)
            attach(self.area)
            return
        if self.path.parent.name == 'online' and self.path.stem == 'gpt':
            from chatgpt_plan_panel import ChatGPTPlanPanel
            ChatGPTPlanPanel(form, value, self.fields, self.render, self.value).pack(fill='x', pady=8)
        if self.path.parent.name == 'online' and self.path.stem in ('gpt', 'gemini'):
            from online_key_panel import add_key_panel
            from api_connection_panel import ApiConnectionPanel
            if self.path.stem != 'gpt' or value.get('connection_mode') != 'chatgpt_plan':
                add_key_panel(form, self.path.stem)
                ApiConnectionPanel(form, self.path.stem, self.value).pack(fill='x', pady=8)
            # Long-term memory of this assistant: the same switch as Mio's memory > Memory switches
            # (memoire_vectorielle.json), shown here with its warning; saved with this page.
            from settings_store import ROOT
            from memory_notes import WARNINGS
            memory_path = ROOT / 'MainApp/config/memoire_vectorielle.json'
            memory_key = self.path.stem + '_memory_enabled'
            stored = read(memory_path).get(memory_key) is True
            variable = tk.BooleanVar(master=form, value=stored if kept_memory is None else kept_memory)
            line = ttk.Frame(form)
            line.pack(fill='x', pady=(10, 2))
            ttk.Checkbutton(line, text='Use long-term memory', variable=variable).pack(anchor='w')
            ttk.Label(line, text=WARNINGS[memory_key], wraplength=520, foreground='#ff5555', justify='left').pack(anchor='w', padx=(22, 0))
            self.memory_link = (memory_path, memory_key, variable, self.path, stored)
        if self.path.name == 'microphone-setup.json':
            from microphone_settings import MicrophoneSettings
            self.microphone_panel = MicrophoneSettings(form, value)
            self.microphone_panel.pack(fill='both', expand=True)
            apply_colors(self.area)
            attach(self.area)
            return
        shown_groups = set()

        def add(data, keys=()):
            if self.path.parent.name == 'online' and self.path.stem == 'gpt' and keys in (('connection_mode',), ('chatgpt_model',)):
                return
            if (self.path.parent.name == 'online' and self.path.stem == 'gpt'
                    and value.get('connection_mode') == 'chatgpt_plan'
                    and keys in (('llm_model',), ('api_key_environment',), ('web_search',))):
                return
            if self.path.parent.name == 'online' and keys == ('model_efforts',):
                return  # shown as the thinking effort list, under the model
            if self.path.parent.name == 'online' and self.path.stem in ('gpt', 'gemini') and keys == ('enabled',):
                return  # Module availability is edited only in General.
            if self.path.name == 'settings.json' and self.path.parent.name == 'Memoire long therme' and keys in (('keyword_count',), ('monthly_after_days',)):
                return  # Historical compatibility values: no keyword selection; months are condensed when the calendar month ends.
            if isinstance(data, dict) and data:
                for key, part in data.items():
                    add(part, keys + (key,))
                return
            if isinstance(data, list) and data and all(isinstance(item, dict) for item in data):
                for index, part in enumerate(data):
                    add(part, keys + (index,))
                return
            # Lists of text are natural multiline fields; object lists use structured JSON.
            if (self.path.parent.name == 'online' and keys and keys[-1] in ('tts_model', 'tts_voice')
                    and value.get('tts_source', 'local') == 'local'):
                return
            from simple_fields import hidden, plain, never_shown
            everyday = self.active_section != 'Advanced'
            if everyday and hidden(self.path, keys):
                return  # background value, kept in its file
            if never_shown(self.path, keys):
                return  # background value, kept in its file
            simple = plain(self.path, keys) if everyday else None
            own_label, own_text = explanations.field(self.path, keys, not everyday)
            title = explanations.group(self.path, keys, not everyday)
            if title and title not in shown_groups:
                shown_groups.add(title)
                ttk.Label(form, text=title, font=('Segoe UI', 11, 'bold'), wraplength=860).pack(anchor='w', pady=(16, 0))
            label = display_label(keys[-1]) if keys else 'Value'
            if simple:
                label = simple[0]
            label = own_label or label
            ttk.Label(form, text=label, wraplength=520).pack(anchor='w', pady=(10, 2))
            if self.path.parent.name == 'online' and self.path.stem == 'gemini' and keys == ('llm_model',):
                from gemini_models_panel import GeminiModelPicker
                picker = GeminiModelPicker(form, data, self.value)
                picker.pack(fill='x')
                get = picker.get
            elif self.path.parent.name == 'online' and keys and keys[-1] == 'tts_source':
                choices = {'Local Mio voice': 'local',
                           'Provider API voice': 'provider'}
                control = tk.StringVar(value=next((label for label, key in choices.items() if key == data),
                                                 'Local Mio voice'))
                box = AnchoredSectionMenu(form, textvariable=control, values=tuple(choices), state='readonly', shown=tr)
                box.pack(fill='x')
                get = lambda control=control: choices[control.get()]
                box.bind('<<ComboboxSelected>>', lambda event: self.render(self.value()))
            elif isinstance(data, bool):
                control = tk.BooleanVar(value=data)
                ttk.Checkbutton(form, text='Enabled', variable=control).pack(anchor='w')
                get = control.get
                from memory_notes import WARNINGS
                if keys and keys[-1] in WARNINGS:
                    ttk.Label(form, text=WARNINGS[keys[-1]], wraplength=520, foreground='#ff5555', justify='left').pack(anchor='w', pady=(2, 0))
                from simple_fields import FIELD_WARNINGS
                if (self.path.name, tuple(keys)) in FIELD_WARNINGS:
                    ttk.Label(form, text=FIELD_WARNINGS[(self.path.name, tuple(keys))], wraplength=520, foreground='#ff5555', justify='left').pack(anchor='w', pady=(2, 0))
                if self.path.name == 'modules.json' and keys == ('face_recognition',):
                    from simple_fields import FACE_WARNING  # same warning as the Face recognition page
                    ttk.Label(form, text=FACE_WARNING, wraplength=520, foreground='#ff5555', justify='left').pack(anchor='w', pady=(2, 0))
                # Mio's general memory switches: when on, say whether the LLM page box overrides them.
                general_memory = (self.path.name == 'modules.json' and keys == ('vector_memory',) or self.path.stem == 'memory-switches' and keys[-1:] in (('enabled',), ('local_memory_enabled',))
                                      and len(keys) == 2 and keys[0] == 'Memory per model' or self.path.name == 'settings.json' and self.path.parent.name == 'Memoire long therme' and keys == ('enabled',))
                if general_memory:
                    from memory_notes import engine_memory_note
                    note = ttk.Label(form, wraplength=520, justify='left')
                    def show_note(*_args, control=control, note=note):
                        if not note.winfo_exists():
                            return
                        text, alert = engine_memory_note(control.get())
                        note.configure(text=tr(text), foreground='#ff5555' if alert else '#e5e7eb')
                        if not note.winfo_manager():
                            note.pack(anchor='w', pady=(2, 0))
                    control.trace_add('write', show_note)
                    show_note()
            else:
                is_lines = isinstance(data, list) and all(isinstance(x, str) for x in data)
                structured = isinstance(data, (dict, list)) and not is_lines
                content = '\n'.join(data) if is_lines else (json.dumps(data, ensure_ascii=False, indent=2) if structured else str(data) if data is not None else 'null')
                control = tk.Text(form, width=1, height=min(10, max(4 if self.path.parent.name == 'online' else 2,
                                                        content.count('\n') + 2)),
                                  wrap='word', font=('Segoe UI', 10), undo=True)
                control.pack(fill='x')
                control.insert('1.0', content)
                read_content = lambda control=control: control.get('1.0', 'end-1c')
                if self.path.parent.name == 'online' and keys:
                    from model_field import install_hint, model_hint
                    hint = model_hint(self.path.stem, keys[-1])
                    if hint:
                        read_content = install_hint(control, hint)
                def get(control=control, old=data, lines=is_lines, structured=structured, read_content=read_content):
                    text = read_content()
                    if lines:
                        return [line.strip() for line in text.splitlines() if line.strip()]
                    if structured or old is None:
                        return json.loads(text)
                    if type(old) in (int, float):
                        return type(old)(text.strip())
                    return text
            help_label = ttk.Label(form, text=own_text or (simple[1] if simple else ''),
                                   wraplength=860, foreground='#475569', justify='left')
            help_label.pack(fill='x', pady=(3, 8))
            help_label.bind('<Configure>', lambda event: event.widget.configure(
                wraplength=max(200, event.width - 12)))
            self.fields.append((keys, get))
            if self.path.parent.name == 'online' and self.path.stem in ('gpt', 'gemini') and keys == ('llm_model',):
                from effort_field import EffortField
                from online_services import REPLY_TOKENS, page_engine
                effort = EffortField(form, value.get('model_efforts'), lambda: page_engine(self.path.stem, value),
                                     lambda: get().strip(), lambda: REPLY_TOKENS)
                effort.pack(fill='x', pady=(0, 8))
                if self.path.stem == 'gemini':
                    picker.selected.trace_add('write', effort.refresh)
                else:
                    for sequence in ('<KeyRelease>', '<FocusOut>'):
                        control.bind(sequence, effort.refresh, add='+')
                self.fields.append((('model_efforts',), effort.value))
        add(value)
        apply_colors(self.area)
        attach(self.area)

    def value(self):
        if self.memory_panel is not None:
            return None
        if self.microphone_panel is not None:
            return self.microphone_panel.value()
        if self.path.suffix != '.json':
            return self.text.get('1.0', 'end-1c')
        if self.raw.get():
            result = json.loads(self.text.get('1.0', 'end-1c'))
            if self.path.parent.name == 'online' and self.path.stem in ('gpt', 'gemini'):
                result['enabled'] = read(self.path)['enabled']
            return result
        result = copy.deepcopy(self.template)
        for keys, get in self.fields:
            if not keys:
                result = get()
                continue
            target = result
            for key in keys[:-1]:
                target = target[key]
            target[keys[-1]] = get()
        if self.path.parent.name == 'online' and not result.get('model_efforts'):
            result.pop('model_efforts', None)  # no entry = automatic
        if self.path.parent.name == 'online' and self.path.stem in ('gpt', 'gemini'):
            result['enabled'] = read(self.path)['enabled']
        return result

    def switch(self):
        requested = self.raw.get()
        self.raw.set(not requested)
        try:
            value = self.value()
            if self.path.name == 'settings.json' and self.path.parent.name == 'Memoire long therme':
                validate(value, self.original)
                import importlib.util
                from settings_store import ROOT
                spec = importlib.util.spec_from_file_location('journal_settings_validation', ROOT / 'MemoireVectorielle/long_term_memory.py')
                journal_rules = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(journal_rules)
                journal_rules.validate(value)
            if self.path.parent.name == 'online' and self.path.stem in ('gpt', 'gemini'):
                value['enabled'] = read(self.path)['enabled']
        except (ValueError, TypeError) as error:
            messagebox.showerror(tr('Invalid value'), tr(str(error)), parent=self)
            return
        self.raw.set(requested)
        self.render(value)

    def save(self):
        if self.memory_panel is not None:
            return self.memory_panel.save()
        if self.path is None:
            return True
        try:
            for panel in self.replies:
                panel.check()
            if self.microphone_panel is not None and not self.microphone_panel.stop_test():
                self.set_status('Input is still closing. Wait a moment, then save again.')
                return False
            value = self.value()
            from context_counter import counter
            if self.path.name == 'settings.json' and self.path.parent.name == 'Memoire long therme':
                validate(value, self.original)
                import importlib.util
                from settings_store import ROOT
                spec = importlib.util.spec_from_file_location('journal_settings_validation', ROOT / 'MemoireVectorielle/long_term_memory.py')
                journal_rules = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(journal_rules)
                journal_rules.validate(value)
            budget = counter(self.path, value)
            if budget and budget[0] > budget[1] and (self.path.suffix == '.txt' or self.path.parent.name == 'online' and self.path.stem in ('gpt', 'gemini')):
                raise ValueError(f'This text is too long: about {budget[0]} / {budget[1]} tokens. Shorten it.')
            if self.path.suffix == '.json':
                template = self.original
                if self.path.name == 'llm.json':  # these two may be left empty
                    template = {key: None if key in ('temperature', 'repeat_penalty', 'model_budgets') else item for key, item in template.items()}
                if self.path.name == 'llm.json' or self.path.parent.name == 'online':  # entries come and go with the choice
                    template = {key: item for key, item in template.items() if key != 'model_efforts'}
                if self.path.name == 'stt_hallucinations.json':
                    from stt_hallucinations import validate as validate_hallucinations
                    validate_hallucinations(value)
                    template = {}
                if self.path.stem == 'people':
                    from reglages_utilisateurs import validate_people
                    validate_people(value)
                    template = {}
                if self.path.stem == 'memory-switches':
                    # Chat history sizes: whole tokens; Mio within its context size, GPT / Gemini within the online cap.
                    if value.get('Conversations kept', {}).get('chat_retention_months', 2) < 2:
                        raise ValueError('Conversations kept (months): 2 or more.')
                if self.path.stem == 'initiative-switches':
                    from idle_initiative import validate as validate_initiative
                    from settings_store import ROOT
                    combined = read(ROOT/'settings/components/initiative.json')
                    for group in value.values():
                        combined.update(group)
                    validate_initiative(combined)
                    from context_injection import validate_pending
                    validate_pending(combined)
                if self.path.name == 'conditions_prompt.json':
                    from avatar_commands import validate_child_avatar
                    modes = value
                    validate_child_avatar(modes.get('child_avatar_id', ''))
                    from mode_people import validate as validate_modes
                    validate_modes(modes)
                    template = dict(template, **{key: dict(template[key], people={}, face_confirm_seconds=None, absence_seconds=None)
                                                  for key in ('child_mode', 'woman_mode') if key in template})
                if self.path.name == 'identity.json' and self.path.parent.name == 'components':
                    from identity_settings import validate as validate_identity
                    validate_identity(value)
                    template = dict(template, display_aliases={}, chat_labels={}, reply_name_replacements={}, memory_entity_aliases={})
                validate(value, template)
                if self.path.name == 'voice_engine.json' and self.path.parent.name == 'components':
                    from voice_routing import validate as validate_voice
                    validate_voice(value)
                if self.path.stem == 'voice-engine':
                    from voice_routing import validate as validate_voice
                    validate_voice(value['Engine'])
                if self.path.name == 'peripheriques_audio.json':
                    from reglages_audio import validate_audio
                    validate_audio(value)
                if self.path.name == 'conditions_prompt.json':
                    for key in ('femme_block_seconds', 'face_arrival_confirm_seconds', 'face_arrival_reset_seconds'):
                        if value[key] < 0:
                            raise ValueError(tr('Enter a delay of 0 second or more.'))
                if self.path.name == 'modules.json':
                    from config_check import assistants
                    assistants(value)
                if self.path.stem == 'assistants-enabled':
                    from settings_store import ROOT
                    if not any(group.get('enabled') for group in value.values()) and not read(ROOT / 'settings/modules.json').get('local_llm_enabled', True):
                        raise ValueError('No assistant is on: turn on Mio, GPT or Gemini.')
                if self.path.name == 'llm.json' and self.path.parent.name == 'components':
                    from local_engine import validate as validate_engine
                    validate_engine(value)
                if self.path.name == 'rvc_voices.json':
                    if any(type(value.get(key)) is not int or value[key] < 0 for key in ('local', 'gemini', 'gpt')):
                        raise ValueError('Mio, Gemini and GPT each need a nonnegative whole RVC slot number.')
                if self.path.name == 'microphone-setup.json':
                    from reglages_audio import validate_audio
                    validate_audio(value['Audio'])
                if self.path.parent.name == 'online':
                    from online_routing import validate_routing, validate_provider
                    if self.path.stem in ('gpt', 'gemini'):
                        validate_provider(value)
                if self.path.stem == 'voice-words':
                    from online_routing import validate_routing
                    from settings_store import ROOT
                    if not value['Wake']:
                        raise ValueError('Words that wake up Mio: enter at least one command.')
                    others = [line.split('#', 1)[0].strip()
                              for path in (ROOT / 'MainApp/trigger').rglob('phrases.txt') if path.parent.name != 'wake_up'
                              for line in path.read_text(encoding='utf-8-sig').splitlines()
                              if line.split('#', 1)[0].strip()]
                    validate_routing(value['Switch'], [*value['Wake'], *others])
                if self.path.name == 'modules.json':
                    from module_settings import validate_modules
                    validate_modules(value)
            elif not value.strip() and self.path.parent.name == 'prompt':
                raise ValueError('A prompt cannot be empty.')
            if self.path.parent.name == 'components':
                from urllib.parse import urlsplit
                for key, item in value.items():
                    if key == 'url' or key.endswith('_url'):
                        parsed = urlsplit(item)
                        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
                            raise ValueError(f'{key}: enter an HTTP(S) URL without credentials')
            before_names = copy.deepcopy(value['Identity']) if self.path.stem == 'people' else None
            renamed = False
            write(self.path, value)
            for panel in self.replies:
                panel.save()
            link = getattr(self, 'memory_link', None)
            if link and link[3] == self.path:
                memory_path, memory_key, variable = link[:3]
                memory = read(memory_path)
                memory[memory_key] = bool(variable.get())
                write(memory_path, memory)
                self.memory_link = link[:4] + (bool(variable.get()),)
            if self.path.stem == 'people':
                from identity_settings import refresh
                refresh(value['Identity'])
                renamed = value['Identity'] != before_names
            if self.path.name == 'identity.json' and self.path.parent.name == 'components':
                from identity_settings import refresh
                refresh(value)
            if self.microphone_panel is not None:
                self.microphone_panel.stop_test()
            self.original = copy.deepcopy(value)
            if self.path.name == 'llm.json':
                self.engine_panel.base = copy.deepcopy(value)  # the next model chosen on this page starts from what is saved
            if renamed:  # a card was renamed: the page starts again from the names saved
                self.load(self.index)
            self.set_status('Saved — applies on startup | ' + str(self.path))
            self.on_saved()
            return True
        except (ValueError, TypeError, OSError) as error:
            messagebox.showerror(tr('Configuration error'), tr('Nothing was saved.') + '\n\n' + tr(str(error)) + '\n\n' + tr(
                'Correct this value, or click “Restore default settings” at the top of the page.' if getattr(self, 'restorable', False)
                else 'Correct this value, then save again.'), parent=self)
            return False

    def quick_setup(self):
        from quick_setup import open_quick_setup
        open_quick_setup(self, lambda: self.context_label.configure(
            text=tr('Quick setup saved. Close and reopen Customize to see the new values.')),
            self.before_quick_save, self.after_quick_save)

    def before_quick_save(self):
        # Saving the page open here later would write its older values over the ones of Quick setup.
        if self.winfo_exists() and self.path is not None and self.memory_panel is None and self.changed():
            raise ValueError('The page open in Customize has unsaved changes. Save it first.')

    def after_quick_save(self):
        if self.winfo_exists() and self.path is not None and self.memory_panel is None:
            self.load(self.index)

    def close(self):
        if self.leave():
            if self.memory_panel is not None:
                old_panel = self.memory_panel
                self.memory_panel = None
                old_panel.destroy()
                del old_panel
                import gc
                gc.collect()
            self.destroy()

    def reload(self):
        if self.memory_panel is not None and self.memory_panel.dirty():
            self.memory_panel.save(on_success=self.on_reload)
            return  # Wait for the asynchronous memory mutation to succeed.
        if self.active_section == 'General' and self.on_restart:
            if self.save():
                self.on_restart()
            return
        if self.save() and self.on_reload:
            self.on_reload()
