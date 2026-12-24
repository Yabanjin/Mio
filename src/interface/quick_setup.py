"""Quick setup: everything Mio needs to run, on one page, in order.

1. Main user, 2. Microphone (with its test bar), 3. Voice sample, 4. Language model.
Mio answers the microphone only for the voices she knows: without one of these four, she cannot talk.

The page starts from the saved settings and one Save button writes them all (the same files Settings edits),
or nothing when something is missing. A model this page does not offer (Gemini API...) can be kept as it is.

It opens by itself the first time the interface starts (settings/components/first_run.json).

API keys go to Windows Credential Manager, never to the project files.
Nothing is started here: the user presses Start afterwards.
"""
import copy
import threading
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from settings_store import ROOT, read, write
from anchored_section_menu import AnchoredSectionMenu  # list drawn inside the window (4K and zoom safe)

PROFILES = {
    'LM Studio on this computer': {'engine': 'lmstudio', 'base': 'http://127.0.0.1:1234', 'launch': True},
    'ChatGPT plan (one click, no API key)': {'engine': 'chatgpt_plan', 'base': 'http://127.0.0.1:1235', 'launch': True},
    'Online provider (OpenAI-compatible API)': {'engine': 'openai', 'base': 'https://api.openai.com', 'launch': False},
}
KEEP = 'Keep the current model'  # an engine this page does not offer stays untouched
CHAT_PATH = '/v1/chat/completions'
LLM_SETTINGS = ROOT / 'settings/components/llm.json'
MODULES = ROOT / 'settings/modules.json'
AUDIO_SETTINGS = ROOT / 'MainApp/config/peripheriques_audio.json'
STARTUP = ROOT / 'settings/components/startup.json'
FIRST_RUN = ROOT / 'settings/components/first_run.json'
PEOPLE = ROOT / 'MainApp/config/contexte_reconnaissance.json'
IDENTITY = ROOT / 'settings/components/identity.json'
VOICES = ROOT / 'Speechbrain/profiles.json'


def first_run_pending():
    """True until Quick setup has been shown once (it then opens only from its button)."""
    try:
        return not read(FIRST_RUN).get('quick_setup_shown', False)
    except (OSError, ValueError):
        return True


def mark_first_run_done():
    write(FIRST_RUN, {'quick_setup_shown': True})


def list_models(base, key, engine=''):
    """Model names offered by an OpenAI-compatible server (``GET <base>/v1/models``),
    or by the ChatGPT plan for the one-click engine."""
    if engine == 'chatgpt_plan':
        from chatgpt_plan import invoke
        return sorted(m['slug'] for m in invoke('models').get('models', []))
    import requests
    headers = {'Authorization': 'Bearer ' + key} if key else {}
    response = requests.get(base.rstrip('/') + '/v1/models', headers=headers, timeout=20)
    response.raise_for_status()
    return sorted({row['id'] for row in response.json().get('data', []) if row.get('id')})


# --- Main user and voice ---

def main_card(people, identity):
    """Card of the main user in General › People ('' when there is none)."""
    aliases = people.get('aliases', {})
    for name in (*identity.get('principal_names', []), identity.get('user_name', '')):
        card = aliases.get(name.casefold(), name)
        if card in aliases.values():
            return card
    return ''


def voice_profile(voices, aliases, card):
    return next((p for p in voices['profiles'] if p['role'] != 'assistant'
                 and aliases.get(p['name'].casefold(), p['name']) == card), None)


def has_voice(profile, base=VOICES.parent):
    return bool(profile) and any((Path(base) / reference).is_file() for reference in profile['reference_files'])


def prepare_person(old, name, birthday, recordings, read=read):
    """Settings of the main user, checked but not written: {'Identity', 'People', 'Voices'}."""
    from reglages_utilisateurs import validate_people
    value = {'Identity': copy.deepcopy(read(IDENTITY)), 'People': copy.deepcopy(read(PEOPLE)), 'Voices': copy.deepcopy(read(VOICES))}
    people, voices, name = value['People'], value['Voices'], name.strip()
    aliases = people.setdefault('aliases', {})
    owner = aliases.get(name.casefold())
    if owner is not None and owner != old:
        raise ValueError('This name already belongs to another person. See General › People.')
    if owner is None:  # new name: the same person is renamed, the former spellings still work
        if old:
            aliases.update({spelling: name for spelling, card in aliases.items() if card == old})
            for key in ('person_texts', 'person_birth_dates'):
                if old in people.get(key, {}):
                    people[key][name] = people[key].pop(old)
        else:
            value['Identity']['principal_names'].append(name)
        aliases[name.casefold()] = name
        people.setdefault('person_texts', {}).setdefault(name, '')
    card = old if owner is not None else name  # another spelling of the same person keeps the card
    dates = people.setdefault('person_birth_dates', {})
    if birthday.strip():
        dates[card] = birthday.strip()
    else:
        dates.pop(card, None)
    profile = voice_profile(voices, aliases, card)
    if profile is None:
        profile = {'name': card, 'role': 'adult', 'prompt': None, 'authorized': True, 'reference_files': []}
        voices['profiles'].append(profile)
    base = VOICES.parent.resolve()
    for path in recordings:
        path = Path(path).resolve()
        reference = path.relative_to(base).as_posix() if path.is_relative_to(base) else str(path)
        if reference not in profile['reference_files']:
            profile['reference_files'].append(reference)
    validate_people(value)
    return value


def write_person(value, read=read, write=write):
    from settings_pages import follow_renamed_people
    follow_renamed_people(ROOT, value, read, write)  # same rules as the People page
    for path, key in ((IDENTITY, 'Identity'), (PEOPLE, 'People'), (VOICES, 'Voices')):
        if read(path) != value[key]:
            write(path, value[key])


# --- Language model ---

def current_model(llm):
    """(choice, server address, model) the page starts with."""
    choice = next((label for label, item in PROFILES.items() if item['engine'] == llm.get('engine', 'lmstudio')), KEEP)
    url = llm.get('url', '')
    base = url[:-len(CHAT_PATH)] if url.endswith(CHAT_PATH) else PROFILES[choice]['base'] if choice in PROFILES else ''
    return choice, base, llm.get('model', '')


def prepare_model(choice, base, model, key, read=read):
    """Settings of the language model, checked but not written; None when they stay as they are."""
    llm = read(LLM_SETTINGS)
    if choice == KEEP or (choice, base.rstrip('/'), model.strip()) == current_model(llm):
        return None
    engine = PROFILES[choice]['engine']
    if engine == 'openai' and not key.strip():
        from online_credentials import read_key
        if not read_key('mio'):
            raise ValueError('Enter the API key of your provider.')
    if engine == 'chatgpt_plan':
        from chatgpt_plan import invoke
        if not invoke('status').get('connected'):
            raise ValueError('Sign in to ChatGPT first.')
    before = dict(llm)
    llm.update(engine=engine, model=model.strip(), url=base.rstrip('/') + CHAT_PATH,
               # LM Studio's own list tells whether the model is loaded; other servers use the standard list.
               health_url=base.rstrip('/') + ('/api/v0/models' if engine == 'lmstudio' else '/v1/models'))
    if engine != before.get('engine'):  # same engine: starting it with Mio stays the user's choice
        llm['launch_with_mio'] = PROFILES[choice]['launch']
    from context_budget import budgets_for  # the context comes with the model
    llm['context_length' if engine == 'lmstudio' else 'online_context_length'] = \
        budgets_for(before, engine, model.strip())['context']
    return llm


def save_all(old, name, birthday, recordings, audio, choice, base, model, key, read=read, write=write):
    """Check the four parts, then write them. A refusal leaves every file as it was."""
    missing = []
    if not name.strip():
        missing.append('your name')
    if audio['microphone_source'] != 'default' and not audio['microphone_name_prefix'].strip():
        missing.append('a microphone')
    if not recordings and not has_voice(voice_profile(read(VOICES), read(PEOPLE).get('aliases', {}), old)):
        missing.append('a voice sample')
    if not model.strip():
        missing.append('a model')
    if missing:
        from i18n import tr
        raise ValueError(tr('Still missing: ') + ', '.join(tr(item) for item in missing) + '.')
    from reglages_audio import validate_audio
    validate_audio(audio)
    person = prepare_person(old, name, birthday, recordings, read)
    llm = prepare_model(choice, base, model, key, read)
    if choice in PROFILES and PROFILES[choice]['engine'] == 'openai' and key.strip():
        from online_credentials import save_key
        save_key('mio', key)
    write_person(person, read, write)
    if audio != read(AUDIO_SETTINGS):
        write(AUDIO_SETTINGS, audio)
    if llm is not None:
        write(LLM_SETTINGS, llm)
    modules = read(MODULES)
    wanted = dict(modules, local_llm_enabled=True, voice_input=True, speech_output=True)
    if wanted != modules:
        write(MODULES, wanted)


# --- Window ---

def scrolling_page(window):
    """Frame that scrolls when the screen is too small for the page."""
    holder = ttk.Frame(window)
    holder.pack(fill='both', expand=True)
    canvas = tk.Canvas(holder, highlightthickness=0, yscrollincrement=24)
    bar = ttk.Scrollbar(holder, orient='vertical', command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    bar.pack(side='right', fill='y')
    canvas.pack(side='left', fill='both', expand=True)
    page = ttk.Frame(canvas, padding=(16, 8))
    item = canvas.create_window(0, 0, window=page, anchor='nw')
    canvas.bind('<Configure>', lambda event: canvas.itemconfigure(item, width=event.width))
    page.bind('<Configure>', lambda event: canvas.configure(scrollregion=(0, 0, event.width, event.height)))
    window._mio_global_scroll = canvas  # mouse wheel, see ui_interaction
    return page


def open_quick_setup(parent, on_saved=lambda: None, before_save=lambda: None, after_save=lambda: None):
    """Open the Quick setup window above ``parent``; ``on_saved`` runs after a successful save.

    ``before_save`` raises ValueError when another open page would later write over this one; ``after_save`` reloads it.
    """
    from i18n import tr
    from model_field import MODEL_WARNING, WARNING_COLOR
    from microphone_settings import CABLE, MicrophoneTest, StatusLabel, list_inputs
    from settings_colors import apply_colors
    from ui_interaction import attach
    from voice_recorder import VoiceRecorder
    window = tk.Toplevel(parent)
    window.title(tr('Mio — Quick setup'))
    window.geometry('780x%d' % min(980, window.winfo_screenheight() - 120))
    window.attributes('-topmost', True)
    window.mio_quick_setup = True  # the chat keeps it in front, see settings_in_front
    footer = ttk.Frame(window, padding=(16, 8))  # one Save for the whole page, always visible
    footer.pack(side='bottom', fill='x')
    page = scrolling_page(window)
    audio_saved = read(AUDIO_SETTINGS)
    card = [main_card(read(PEOPLE), read(IDENTITY))]
    recordings = []

    def section(title):
        box = ttk.LabelFrame(page, text=title, padding=10)
        box.pack(fill='x', pady=(0, 10))
        return box

    def entry(box, title, variable, **options):
        ttk.Label(box, text=title).pack(anchor='w', pady=(6, 2))
        widget = ttk.Entry(box, textvariable=variable, **options)
        widget.pack(fill='x')
        return widget

    def message(box, text='', **options):
        label = StatusLabel(box, text=text, wraplength=700, justify='left', **options)
        label.pack(fill='x', pady=2)
        return label

    # 1. Main user
    box = section('1. Main user')
    name = tk.StringVar(window, value=card[0])
    birthday = tk.StringVar(window, value=read(PEOPLE).get('person_birth_dates', {}).get(card[0], ''))
    entry(box, 'Your name', name)
    entry(box, 'Birth date (optional, DD/MM/YYYY)', birthday)

    # 2. Microphone
    box = section('2. Microphone')
    default = tr('Windows default input')
    inputs, problem = {default: None}, ''
    try:
        import sounddevice
        inputs.update(list_inputs(sounddevice))
    except Exception as error:
        problem = tr('Unable to list inputs: ') + str(error)
    chosen = default
    if audio_saved.get('microphone_source', 'device') == 'device':
        saved = audio_saved['microphone_name_prefix'].strip()
        chosen = next((label for label, found in inputs.items() if found and saved and found[0].startswith(saved)), '')
        if not chosen and saved:  # unplugged: kept, never replaced silently
            chosen = saved + tr(' (not connected)')
        if chosen:
            inputs[chosen] = (saved, audio_saved['microphone_hostapi'])
    microphone = tk.StringVar(window, value=chosen)

    def audio_config():
        """Audio settings with the microphone chosen on this page, saved or not."""
        if microphone.get() == default:
            return dict(audio_saved, microphone_source='default')
        device, api = inputs.get(microphone.get(), ('', audio_saved['microphone_hostapi']))
        return dict(audio_saved, microphone_source='device', microphone_name_prefix=device, microphone_hostapi=api)

    def boost_config(config):
        cable = config['microphone_source'] == 'device' and config['microphone_name_prefix'].startswith(CABLE)
        return read(STARTUP)['programs']['microphone_utility'] if cable else None

    menu = AnchoredSectionMenu(box, textvariable=microphone, values=tuple(inputs), state='readonly')
    menu.pack()
    warning = message(box, foreground='#a23b16')
    test = MicrophoneTest(box, audio_config, boost_config, before=lambda: recorder.close())
    test.pack(fill='x')

    def microphone_changed(_event=None):
        test.stop()
        recorder.close()
        boost = boost_config(audio_config())
        warning.configure(text='“CABLE Output” needs MicroBoost, which is off: turn it on in Voice capture › Microphone, or choose your microphone.'
                          if boost is not None and not boost['launch_with_mio'] else problem)
    menu.bind('<<ComboboxSelected>>', microphone_changed)

    # 3. Voice sample
    box = section('3. Voice sample')
    known = message(box)

    def show_voice():
        found = has_voice(voice_profile(read(VOICES), read(PEOPLE).get('aliases', {}), card[0]))
        known.configure(text='New recording ready. Click Save at the bottom so Mio uses it.' if recordings else
                        'A voice is already saved for you. Record again if your microphone changed.' if found else
                        'No voice yet: Mio answers the microphone only for the voices she knows.')

    def person():
        test.stop()  # one microphone use at a time
        return name.get()

    def keep(path):
        recordings.append(path)
        show_voice()
        return 'Recording kept. Click Save at the bottom so Mio uses it.'
    recorder = VoiceRecorder(box, person, keep, wraplength=700, audio_config=audio_config)
    recorder.pack(fill='x')

    # 4. Language model
    box = section('4. Language model')
    message(box, MODEL_WARNING, foreground=WARNING_COLOR, font=('Segoe UI', 10, 'bold'))
    start, start_base, start_model = current_model(read(LLM_SETTINGS))
    choices = {tr(label): label for label in PROFILES}
    if start == KEEP:
        choices = {tr(KEEP) + ' (' + start_model + ')': KEEP, **choices}
    profile = tk.StringVar(window, value=next(shown for shown, label in choices.items() if label == start))
    base, model = tk.StringVar(window, value=start_base), tk.StringVar(window, value=start_model)
    secret = tk.StringVar(window)
    selected = lambda: choices[profile.get()]
    engine = lambda: PROFILES[selected()]['engine'] if selected() != KEEP else ''
    profiles = AnchoredSectionMenu(box, textvariable=profile, values=tuple(choices), state='readonly')
    profiles.pack()
    address = entry(box, 'Server address (without /v1)', base)
    key_entry = entry(box, 'API key (online provider only; leave empty to keep the saved key)', secret, show='•')
    ttk.Label(box, text='Reply model').pack(anchor='w', pady=(6, 2))
    models = AnchoredSectionMenu(box, textvariable=model, state='readonly')
    models.pack()
    model_entry = ttk.Entry(box, textvariable=model)
    model_entry.pack(fill='x', pady=(3, 0))
    row = ttk.Frame(box)
    row.pack(fill='x', pady=(8, 2))
    model_status = message(box)

    def later(action):
        """Run action in the window from a worker thread; the window may be closed meanwhile."""
        try:
            window.after(0, action)
        except (RuntimeError, tk.TclError):
            pass

    say_model = lambda text: model_status.configure(text=text)

    def fields_state():
        kind = engine()
        address.configure(state='normal' if kind in ('lmstudio', 'openai') else 'disabled')
        key_entry.configure(state='normal' if kind == 'openai' else 'disabled')
        models.configure(state='readonly' if kind else 'disabled')
        model_entry.configure(state='normal' if kind else 'disabled')
        sign_in.configure(state='normal' if kind == 'chatgpt_plan' else 'disabled')
        load.configure(state='normal' if kind else 'disabled')

    def profile_changed(_event=None):
        same = selected() == start
        base.set(start_base if same else PROFILES[selected()]['base'])
        model.set(start_model if same else '')
        models.configure(values=())
        fields_state()
        say_model('' if selected() == KEEP else
                  'Press "Sign in to ChatGPT", then "Load available models".' if engine() == 'chatgpt_plan' else
                  'Click “Load available models”, then choose one.')
    profiles.bind('<<ComboboxSelected>>', profile_changed)

    def sign_in_chatgpt():
        say_model('A browser window opens: sign in to ChatGPT, then come back here.')

        def work():
            try:
                from chatgpt_plan import invoke
                result = invoke('login')
                text = 'Signed in to ChatGPT' + (': ' + result['email'] if result.get('email') else '.') + ' Now load the models.'
            except Exception as error:
                text = str(error)
            later(lambda: say_model(text))
        threading.Thread(target=work, daemon=True, name='Mio-QuickSetup-ChatGPT').start()

    def load_models():
        say_model('Reading the available models…')
        kind, server, typed = engine(), base.get(), secret.get().strip()

        def work():
            try:
                from online_credentials import read_key
                names = list_models(server, typed or (read_key('mio') if kind == 'openai' else ''), kind)
            except Exception as error:
                text = ('Could not list the ChatGPT models: sign in first. ' + str(error) if kind == 'chatgpt_plan' else
                        'Could not list the models. Check the address, the key, '
                        'and that LM Studio is open with its server started.')
                later(lambda: say_model(text))
                return

            def show():
                if engine() != kind:
                    return  # another choice was made meanwhile
                models.configure(values=names)
                if names and model.get() not in names:
                    model.set(names[0])
                say_model('Choose a reply model. Being listed does not guarantee free quota.' if names
                          else 'The server answered but lists no model. Load one in LM Studio first.')
            later(show)
        threading.Thread(target=work, daemon=True, name='Mio-QuickSetup-Models').start()

    sign_in = ttk.Button(row, text='Sign in to ChatGPT', command=sign_in_chatgpt)
    sign_in.pack(side='left', padx=(0, 8))
    load = ttk.Button(row, text='Load available models', command=load_models)
    load.pack(side='left')
    fields_state()

    def save():
        nonlocal start, start_base, start_model
        test.stop()
        recorder.close()
        try:
            before_save()
            save_all(card[0], name.get(), birthday.get(), recordings, audio_config(),
                     selected(), base.get(), model.get(), secret.get())
        except Exception as error:
            status.configure(text=tr('Nothing was saved.') + ' ' + tr(str(error)))
            return
        audio_saved.update(read(AUDIO_SETTINGS))
        start, start_base, start_model = current_model(read(LLM_SETTINGS))
        card[0] = main_card(read(PEOPLE), read(IDENTITY))
        name.set(card[0])
        secret.set('')
        recordings.clear()
        show_voice()
        status.configure(text='Saved. Everything is ready: click Start (if Mio is already running, restart her).')
        on_saved()
        after_save()

    ttk.Button(footer, text='Save', command=save).pack(side='right', padx=(8, 0))
    status = StatusLabel(footer, text='Fill in the four parts, then click Save.', wraplength=560, justify='left')
    status.pack(side='left', fill='x', expand=True)
    show_voice()
    microphone_changed()
    apply_colors(window)  # dark like Settings, and translated
    attach(window)
    return window
