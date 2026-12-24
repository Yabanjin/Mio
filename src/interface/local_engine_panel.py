"""Mio's language model page: connection, model and reply settings, in three plain blocks.

* LM Studio on this computer: Mio starts it and loads the model in the background (nothing to set up).
* ChatGPT plan: one-click sign-in, Mio's own local bridge.
* External server (OpenAI-compatible: Ollama, KoboldCpp, an online API...): Mio starts nothing;
  the user runs that server and gives its address here.

Every LLM setting lives here and in settings/components/llm.json only (single source):
temperature, repeat penalty and reply length included.
"""
import copy
import json
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from anchored_section_menu import AnchoredSectionMenu
from effort_field import plan_levels, router_levels
from i18n import tr
from local_engine import request, validate
from model_field import MODEL_WARNING, WARNING_COLOR

# Shown name -> engine value written in llm.json
SOFTWARE = {'LM Studio on this computer': 'lmstudio',
            'ChatGPT plan (one click)': 'chatgpt_plan',
            'Gemini (Google API key)': 'gemini_api',
            'OpenAI API (GPT API key)': 'openai_api',
            'Claude (Anthropic API key)': 'anthropic_api',
            'OpenRouter (one key, many providers)': 'openrouter_api',
            'OpenCode Zen (API key)': 'opencode_api',
            'Other server (Ollama, KoboldCpp…)': 'openai'}
# Online APIs: fixed official addresses (nothing to look for). Gemini / OpenAI share the key of their own page;
# Claude and OpenRouter have their own key. Anthropic offers an OpenAI-compatible address (…/v1/chat/completions).
API_BASE = {'gemini_api': 'https://generativelanguage.googleapis.com/v1beta/openai', 'openai_api': 'https://api.openai.com/v1',
            'anthropic_api': 'https://api.anthropic.com/v1', 'openrouter_api': 'https://openrouter.ai/api/v1',
            'opencode_api': 'https://opencode.ai/inference/openai/v1'}
# Model lists at another address than <base>/models.
API_MODELS_URL = {'opencode_api': 'https://opencode.ai/inference/v1/models'}
# OpenCode lists every model; these families use other request formats (Anthropic, Responses, Google) that Mio does not speak.
OPENCODE_OTHER_FORMATS = ('claude-', 'gpt-', 'gemini-', 'grok', 'muse-', 'jev-', 'qwen3.8-flash', 'qwen3.6-plus', 'qwen3.5-plus')
API_KEY = {'gemini_api': 'gemini', 'openai_api': 'gpt', 'anthropic_api': 'anthropic', 'openrouter_api': 'openrouter',
           'opencode_api': 'opencode'}
# Cheapest models that work for conversation (tested 6 Dec 2026); any other can be chosen in the list.
# OpenRouter: no default, the user reads its list and picks one (models ending in :free cost nothing).
API_MODEL = {'gemini_api': 'gemini-3.5-flash-lite', 'openai_api': 'gpt-4o-mini', 'anthropic_api': 'claude-haiku-5-5', 'openrouter_api': '',
             'opencode_api': 'glm-5.3-flash'}
API_NOTE = {'gemini': 'Same key as the Gemini page. Then click “Read the models of the server” and choose a model.',
            'gpt': 'Same key as the GPT page. Then click “Read the models of the server” and choose a model.',
            'anthropic': 'Key of Anthropic, the maker of Claude. You pay for what you use; it is separate from a Claude subscription. The model Claude Haiku is chosen at first: click “Read the models of the server” to choose another one.',
            'openrouter': 'OpenRouter gives access to many models with a single key (Claude, Gemini, Llama, Mistral…). Click “Read the models of the server” and choose one. Those whose name ends in :free cost nothing, with a daily limit.',
            'opencode': 'OpenCode key: create it on opencode.ai/console, Account, Personal API keys. The paid models and the Go plan work here. The free models only work in the OpenCode application.'}
DEFAULT_BASE = {'lmstudio': 'http://127.0.0.1:1234', 'chatgpt_plan': 'http://127.0.0.1:1235', 'openai': 'http://127.0.0.1:8080', **API_BASE}


def engine_kind(engine):
    """Older engine values (ollama, koboldcpp) are external servers: Mio no longer starts them."""
    return engine if engine in ('lmstudio', 'chatgpt_plan', *API_BASE) else 'openai'


def base_address(url):
    """Server address without the API path, e.g. http://127.0.0.1:1234."""
    for suffix in ('/v1/chat/completions', '/v1/models', '/api/v0/models'):
        if url.endswith(suffix):
            return url[:-len(suffix)]
    return url.rstrip('/')


def lm_studio(action, config, timeout=20):
    """Ask MainApp/local_engine.py, in the Python that has LM Studio's library: {'downloaded', 'loaded'} or {'error'}."""
    root = Path(__file__).resolve().parent.parent
    python = root / 'LM Studio/env/Scripts/python.exe'
    try:
        done = subprocess.run([str(python) if python.is_file() else sys.executable, str(root / 'MainApp/local_engine.py'), action],
                              input=json.dumps(config).encode(), capture_output=True, timeout=timeout,
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return json.loads(done.stdout.decode('utf-8', 'replace').strip().splitlines()[-1])
    except subprocess.TimeoutExpired:
        return {'error': 'LM Studio took too long to answer.'}
    except (OSError, ValueError, IndexError):
        return {'error': 'LM Studio does not answer.'}


class LocalEnginePanel(ttk.Frame):
    def __init__(self, parent, value, fields):
        super().__init__(parent)
        self.base = copy.deepcopy(value)
        self.base.setdefault('gpu', {})
        self.results = queue.Queue()
        self.efforts_read = queue.Queue()  # thinking levels given by the service with its model list
        self.poll_id = None
        self.bind('<Destroy>', self.destroyed, add='+')
        kind = engine_kind(self.base.get('engine', 'lmstudio'))
        names = {engine: name for name, engine in SOFTWARE.items()}
        self.software = tk.StringVar(self, value=names[kind])
        self.address = tk.StringVar(self, value=base_address(self.base.get('url', DEFAULT_BASE[kind])))
        self.model = tk.StringVar(self, value=self.base.get('model', ''))
        # Context size, recent chat and memories: one set per model, filled in as soon as a model is chosen.
        self.context, self.history, self.memory = (tk.StringVar(self) for _ in range(3))
        self.filling = False
        self.show_budgets()
        self.gpu = tk.StringVar(self, value=json.dumps(self.base.get('gpu') or {}))
        self.temperature = tk.StringVar(self, value='' if self.base.get('temperature') is None else str(self.base['temperature']))
        self.penalty = tk.StringVar(self, value='' if self.base.get('repeat_penalty') is None else str(self.base['repeat_penalty']))
        self.max_tokens = tk.StringVar(self, value=str(self.base.get('conversation_max_tokens', 1024)))
        self.online_images = tk.BooleanVar(self, value=self.base.get('online_images') is True)
        self.online_memory = tk.BooleanVar(self, value=self.base.get('online_memory') is True)

        ttk.Label(self, text='Mio’s language model', font=('Segoe UI', 12, 'bold')).pack(anchor='w')
        ttk.Label(self, text=MODEL_WARNING, wraplength=840, justify='left', foreground=WARNING_COLOR,
                  font=('Segoe UI', 10, 'bold')).pack(fill='x', pady=(6, 10))

        # 1. Connection
        block = self.block('1. Connection')
        self.label(block, 'Software')
        menu = AnchoredSectionMenu(block, textvariable=self.software, values=tuple(SOFTWARE), state='readonly', width=40, shown=tr)
        menu.pack(fill='x')
        menu.bind('<<ComboboxSelected>>', self.software_changed)
        self.note(block, 'Where Mio’s brain runs: LM Studio on this computer, your ChatGPT account, or another server.')
        self.address_row = ttk.Frame(block)
        self.label(self.address_row, 'Server address (without /v1)')
        ttk.Entry(self.address_row, textvariable=self.address, width=40).pack(anchor='w')
        self.address_row.pack(fill='x')
        self.key_row = ttk.Frame(block)
        from online_key_panel import add_key_panel
        add_key_panel(self.key_row, 'mio')
        self.note(self.key_row, 'Only for the online services that ask for a key. Windows keeps it safely.')
        # Online APIs: one key panel each (Gemini / OpenAI: same saved key as their own pages), then the model list below.
        self.api_rows = {}
        for api, provider in API_KEY.items():
            row = ttk.Frame(block)
            add_key_panel(row, provider)
            self.note(row, API_NOTE[provider])
            self.api_rows[api] = row
        self.sign_in_row = ttk.Frame(block)
        ttk.Button(self.sign_in_row, text='Sign in to ChatGPT', command=self.sign_in).pack(anchor='w', pady=4)
        # What may leave this computer (ChatGPT plan and external servers only; LM Studio stays local).
        from memory_notes import WARNINGS
        self.privacy_row = ttk.Frame(block)
        for variable, text, key in ((self.online_images, 'Send images to this engine', 'online_images'),
                                    (self.online_memory, 'Use long-term memory with this engine', 'online_memory')):
            line = ttk.Frame(self.privacy_row)
            line.pack(fill='x', pady=(6, 0))
            ttk.Checkbutton(line, text=text, variable=variable).pack(anchor='w')
            ttk.Label(line, text=WARNINGS[key], wraplength=520, foreground='#ff5555', justify='left').pack(anchor='w', padx=(22, 0))

        # 2. Model
        block = self.block('2. Model')
        self.label(block, 'Model')
        self.model_menu = AnchoredSectionMenu(block, textvariable=self.model, values=(self.model.get(),), state='readonly', width=40)
        self.model_menu.pack(fill='x')
        ttk.Entry(block, textvariable=self.model, width=40).pack(anchor='w', pady=(3, 0))
        buttons = ttk.Frame(block)
        buttons.pack(anchor='w', pady=4)
        ttk.Button(buttons, text='Read the models of the server', command=self.models).pack(side='left')
        # Same idea as the Gemini page's test, for every kind of connection; free (reads the model list only).
        ttk.Button(buttons, text='Test the connection', command=self.test_connection).pack(side='left', padx=(8, 0))
        self.load_button = ttk.Button(buttons, text='Load the model', command=self.load_model)  # LM Studio only
        self.test_status = ttk.Label(block, text='', wraplength=520, justify='left')
        self.test_status.pack(anchor='w')
        self.test_results = queue.Queue()
        self.test_poll = None
        self.note(block, 'Choose the model in the list, or type its name.')
        from effort_field import EffortField
        self.effort = EffortField(block, self.base.get('model_efforts'), self.kind, self.model_name, self.max_tokens.get)
        self.effort.pack(fill='x')
        self.model.trace_add('write', self.effort.refresh)
        self.gpu_row = ttk.Frame(block)
        self.label(self.gpu_row, 'Graphics card for LM Studio (JSON, {} = automatic)')
        ttk.Entry(self.gpu_row, textvariable=self.gpu).pack(fill='x')
        self.note(self.gpu_row, 'mainGpu picks the card, disabledGpus excludes cards, ratio sets how much of the model goes '
                                'to the GPU (1.0 = maximum). Numbers are LM Studio’s; a single card is usually 0.')

        # 3. Context: predefined for each model, kept for each model
        block = self.block('3. Context of this model')
        self.note(block, 'Already set for you: these values come with each model and are kept for each model. '
                         'Nothing to do when you change engine.')
        for text, variable in (('Context size (tokens, 40000 at most)', self.context), ('Recent chat reread at each message (tokens)', self.history),
                               ('Memories given at each message (tokens)', self.memory)):
            self.label(block, text)
            ttk.Entry(block, textvariable=variable).pack(fill='x')
        self.note(block, 'The context is what Mio keeps in mind while you talk. Change only its size: the rest follows by itself. Larger: she remembers more of the conversation, but answers a little later and, online, it costs more. A token is about 3 or 4 letters.')
        self.context_note = ttk.Label(block, text='', wraplength=540, foreground='#94a3b8', justify='left')
        self.context_note.pack(anchor='w', fill='x', pady=(2, 4))
        ttk.Button(block, text='Predefined values of this model', command=self.predefined).pack(anchor='w', pady=4)

        # 4. Replies
        block = self.block('4. Replies')
        self.label(block, 'Creativity (empty = automatic)')
        ttk.Entry(block, textvariable=self.temperature).pack(fill='x')
        self.note(block, 'From 0 to 2. Lower: Mio stays true to her personality. Higher: more varied replies.')
        # Sent to LM Studio only: shown with LM Studio only, its value is kept when another engine is chosen.
        self.penalty_row = ttk.Frame(block)
        self.label(self.penalty_row, 'Avoid repeating (empty = automatic)')
        ttk.Entry(self.penalty_row, textvariable=self.penalty).pack(fill='x')
        self.note(self.penalty_row, 'Only for models on this computer (LM Studio): online engines do not use it, so it is hidden with them. '
                                    'From 1 to 2. Higher: Mio repeats her own words less; too high, her sentences become odd.')

        self.status = ttk.Label(self, wraplength=550)
        self.status.pack(fill='x', pady=6)
        self.software_changed()
        self.model.trace_add('write', self.show_budgets)
        self.context.trace_add('write', self.context_changed)
        fields.append(((), self.value))

    # Layout helpers
    def block(self, title):
        frame = ttk.LabelFrame(self, text=title, padding=8)
        frame.pack(fill='x', pady=6)
        return frame

    def label(self, parent, text):
        ttk.Label(parent, text=text, wraplength=540).pack(anchor='w', pady=(6, 0))

    def note(self, parent, text):
        ttk.Label(parent, text=text, wraplength=540, foreground='#94a3b8', justify='left').pack(anchor='w', fill='x', pady=(2, 4))

    def kind(self):
        return SOFTWARE[self.software.get()]

    def model_name(self):
        return self.model.get().strip().removeprefix('models/')

    def fill(self, budgets):
        self.filling = True
        try:
            self.context.set(str(budgets['context']))
            self.history.set(str(budgets['history']))
            self.memory.set(str(budgets['memory']))
        finally:
            self.filling = False

    def show_budgets(self, *_args):
        """Values of the model shown: the user's own ones if any, else the predefined ones."""
        from context_budget import budgets_for
        if self.model.get() != '-':  # placeholder while the list is read
            self.fill(budgets_for(self.base, self.kind(), self.model_name()))

    def predefined(self):
        from context_budget import predefined_budgets, predefined_context
        context = predefined_context(self.kind())
        self.fill({'context': context, **predefined_budgets(context)})

    def context_changed(self, *_args):
        """Recent chat and memories follow the context size typed by the user."""
        from context_budget import predefined_budgets
        if self.filling or not self.context.get().strip().isdigit():
            return
        self.fill({'context': self.context.get().strip(), **predefined_budgets(int(self.context.get()))})

    def software_changed(self, _event=None):
        """Show only what the chosen software needs; fill in its usual address."""
        kind = self.kind()
        if _event is not None:
            self.address.set(DEFAULT_BASE[kind])
            if kind in API_MODEL:
                self.model.set(API_MODEL[kind])  # cheapest by default; conversation needs no more
            self.show_budgets()
        self.effort.refresh()
        self.penalty_row.pack_forget()
        self.load_button.pack_forget()
        if kind == 'lmstudio':
            self.penalty_row.pack(fill='x')
            self.load_button.pack(side='left', padx=(8, 0))
        self.context_note.configure(text=tr('LM Studio: load the model in LM Studio with at least this context size. A larger one needs more memory on the graphics card.')
                                    if kind == 'lmstudio' else '')
        rows = ((self.address_row, kind == 'openai'), (self.key_row, kind == 'openai'),
                *((row, kind == api) for api, row in self.api_rows.items()),
                (self.sign_in_row, kind == 'chatgpt_plan'), (self.privacy_row, kind != 'lmstudio'))
        for row, _wanted in rows:  # repack in order, so the rows keep their place
            row.pack_forget()
        for row, wanted in rows:
            if wanted:
                row.pack(fill='x')

    # Reading the page
    def value(self):
        from response_language import optional_repeat_penalty, optional_temperature
        result = copy.deepcopy(self.base)
        kind = self.kind()
        base = (self.address.get().strip() or DEFAULT_BASE[kind]).rstrip('/')
        if kind in API_BASE:
            base = API_BASE[kind]
        elif kind != 'openai':
            base = base if base.startswith('http://127.0.0.1') or base.startswith('http://localhost') else DEFAULT_BASE[kind]
        result['engine'] = kind
        # Only for the ChatGPT plan and external servers; LM Studio keeps everything on this computer.
        result['online_images'] = bool(self.online_images.get())
        result['online_memory'] = bool(self.online_memory.get())
        # Online APIs already include their version in the address (…/v1beta/openai, …/v1).
        version = '' if kind in API_BASE else '/v1'
        result['url'] = base + version + '/chat/completions'
        # LM Studio's own list tells whether the model is loaded; other servers use the standard list.
        result['health_url'] = API_MODELS_URL.get(kind) or base + ('/api/v0/models' if kind == 'lmstudio' else version + '/models')
        result['model'] = self.model.get().strip().removeprefix('models/')
        result.pop('model_efforts', None)
        if self.effort.value():  # no entry = automatic
            result['model_efforts'] = self.effort.value()
        from context_budget import check_budgets, with_budgets
        try:
            context, history, memory = (int(v.get()) for v in (self.context, self.history, self.memory))
        except ValueError:
            raise ValueError('Context of this model: enter whole numbers of tokens.') from None
        budgets = with_budgets(self.base, kind, result['model'], context, history, memory)
        result.update({key: budgets[key] for key in ('context_length', 'online_context_length', 'model_budgets') if key in budgets})
        try:
            result['gpu'] = json.loads(self.gpu.get() or '{}')
        except ValueError:
            raise ValueError('Graphics card: enter a JSON object, for example {}.') from None
        if not isinstance(result['gpu'], dict):
            raise ValueError('Graphics card: enter a JSON object, for example {}.')
        result['launch_with_mio'] = kind in ('lmstudio', 'chatgpt_plan')
        result['temperature'] = optional_temperature(self.temperature.get())
        result['repeat_penalty'] = optional_repeat_penalty(self.penalty.get())
        try:
            maximum = int(self.max_tokens.get())
        except ValueError:
            raise ValueError('Maximum reply length: enter a whole number of tokens.') from None
        from context_budget import local_profile
        reserve = int(local_profile()['reserves']['output'])
        if not 64 <= maximum <= reserve:
            raise ValueError(f'Maximum reply length: from 64 to {reserve} tokens (reply reserve of the context budget).')
        result['conversation_max_tokens'] = maximum
        validate(result)
        check_budgets(context, history, memory)
        return result

    # Server lists and sign-in, in the background
    def models(self):
        if self.poll_id is not None:
            return
        empty = not self.model.get().strip()
        if empty:  # reading the list needs no model yet (OpenRouter starts empty)
            self.model.set('-')
        try:
            config = self.value()
        except ValueError as error:
            self.status.configure(text=tr(str(error)))
            return
        finally:
            if empty:
                self.model.set('')
        kind = config['engine']
        self.status.configure(text=tr('Reading the models…'))

        def work():
            try:
                if kind == 'chatgpt_plan':
                    from chatgpt_plan import invoke
                    rows = invoke('models').get('models', [])
                    names = [m['slug'] for m in rows]
                    self.efforts_read.put((kind, plan_levels(rows)))
                elif kind == 'lmstudio':
                    found = lm_studio('models', config)
                    if 'error' in found:
                        raise ValueError('LM Studio does not answer. “Load the model” opens it, or type the name yourself.')
                    names = found['downloaded']
                else:
                    rows = request(config['health_url'], kind=kind).get('data', [])
                    self.efforts_read.put((kind, router_levels(rows)))
                    names = sorted({str(r['id']).removeprefix('models/') for r in rows if r.get('id')})
                    if kind == 'opencode_api':
                        names = [n for n in names if not n.startswith(OPENCODE_OTHER_FORMATS)]
                self.results.put((names, None))
            except Exception as error:
                self.results.put(([], str(error)))
        threading.Thread(target=work, daemon=True).start()
        self.poll_id = self.after(100, self.collect)

    def sign_in(self):
        if self.poll_id is not None:
            return
        self.status.configure(text=tr('A browser window opens: sign in to ChatGPT, then come back here.'))

        def work():
            try:
                from chatgpt_plan import invoke
                result = invoke('login')
                self.results.put(([], tr('Signed in to ChatGPT') + (': ' + result['email'] if result.get('email') else '.') + tr(' Now read the models.')))
            except Exception as error:
                self.results.put(([], str(error)))
        threading.Thread(target=work, daemon=True).start()
        self.poll_id = self.after(100, self.collect)

    def collect(self):
        try:
            names, message = self.results.get_nowait()
        except queue.Empty:
            self.poll_id = self.after(100, self.collect)
            return
        self.poll_id = None
        while not self.efforts_read.empty():
            self.effort.announce(*self.efforts_read.get_nowait())
        if names:
            self.model_menu.configure(values=names)
        self.status.configure(text=message or (str(len(names)) + tr(' model(s). Choose one, then Save + Reload.')))

    def test_connection(self):
        """Check the settings shown on the page (even unsaved): server or key, then the chosen model.
        Free: only the model list is read, no text is generated."""
        if self.test_poll is not None:
            return
        try:
            config = self.value()
        except ValueError as error:
            self.test_status.configure(text=tr(str(error)), foreground='#ff5555')
            return
        kind, model = config['engine'], config['model']
        self.test_status.configure(text=tr('Testing…'), foreground='#e5e7eb')

        def work():
            try:
                if kind == 'chatgpt_plan':
                    from chatgpt_plan import invoke
                    if not invoke('status').get('connected'):
                        raise LookupError('Not signed in: click “Sign in to ChatGPT”.')
                    names = [m['slug'] for m in invoke('models').get('models', [])]
                    found = model in names
                    message = 'Signed in, model available.' if found else 'Signed in, but this model is not offered on your account.'
                elif kind == 'lmstudio':
                    known = lm_studio('models', config)
                    if 'error' in known:
                        raise LookupError('LM Studio does not answer. “Load the model” opens it, or start Mio.')
                    found = model in known['loaded']
                    message = 'Connection OK, model loaded.' if found else 'LM Studio answers, but this model is not loaded.'
                else:
                    from llm_auth import llm_key
                    if kind in API_KEY and not llm_key(kind):
                        raise LookupError('No key saved: enter it in the key box above, then Save key locally.')
                    data = request(config['health_url'], kind=kind)
                    rows = data.get('data', [])
                    bare = lambda name: str(name or '').removeprefix('models/')
                    row = next((r for r in rows if bare(r.get('id')) == bare(model)), None)
                    found = row is not None
                    message = ('Key OK, model found.' if kind in API_KEY else 'Server OK, model found.') if found else \
                              'Connected, but this model is not in the list: choose one with “Read the models of the server”.'
                self.test_results.put((message, found))
            except LookupError as error:
                self.test_results.put((str(error), False))
            except Exception as error:
                code = getattr(error, 'code', None)
                if code in (401, 403) or (code in (400, 404) and kind in API_KEY):  # Google answers 400
                    text = 'Key refused: check the key in the box above.'
                elif kind == 'chatgpt_plan':
                    text = 'ChatGPT connection failed: sign in again.'
                else:
                    text = 'Server unreachable at this address.'
                self.test_results.put((text, False))
        threading.Thread(target=work, daemon=True).start()
        self.test_poll = self.after(100, self.collect_test)

    def load_model(self):
        """Load the model shown, even before saving; LM Studio is opened if needed."""
        if self.test_poll is not None:
            return
        try:
            config = self.value()
        except ValueError as error:
            self.test_status.configure(text=tr(str(error)), foreground='#ff5555')
            return
        self.load_button.configure(state='disabled')
        self.test_status.configure(text=tr('Loading the model in LM Studio… This can take a minute.'), foreground='#e5e7eb')

        def work():
            result = lm_studio('load', config, timeout=300)
            self.test_results.put((result['error'], False) if 'error' in result else ('Model loaded. Click Save + Reload: Mio then uses it.', True))
        threading.Thread(target=work, daemon=True).start()
        self.test_poll = self.after(100, self.collect_test)

    def collect_test(self):
        try:
            message, good = self.test_results.get_nowait()
        except queue.Empty:
            self.test_poll = self.after(100, self.collect_test)
            return
        self.test_poll = None
        if self.winfo_exists():
            self.load_button.configure(state='normal')
            self.test_status.configure(text=tr(message), foreground='#4ade80' if good else '#ff5555')

    def destroyed(self, event):
        if event.widget is self and self.test_poll is not None:
            self.after_cancel(self.test_poll)
            self.test_poll = None
        if event.widget is self and self.poll_id is not None:
            self.after_cancel(self.poll_id)
            self.poll_id = None
