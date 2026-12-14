"""Quick setup: the least needed to talk to Mio, in one window: your name, your voice, her language model, the microphone.

The name and the voice are those of your card on General > People.
The list of engines, their addresses and their models are those of Mio's language model page
(local_engine_panel.py): LM Studio, ChatGPT plan, Gemini, OpenAI, Claude, OpenRouter, OpenCode, other server.

It opens by itself the first time the interface starts (settings/components/first_run.json).
API keys go to Windows Credential Manager, never to the project files.
Start Mio saves, then does the same as the Start button of the main window.
"""
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from settings_store import ROOT, read, write
from anchored_section_menu import AnchoredSectionMenu  # list drawn inside the window (4K and zoom safe)
from local_engine_panel import API_KEY, API_MODEL, DEFAULT_BASE, NO_KEY, SOFTWARE, available_models, base_address, check_connection, connection, engine_kind

LLM_SETTINGS = ROOT / 'settings/components/llm.json'
MODULES = ROOT / 'settings/modules.json'
AUDIO_SETTINGS = ROOT / 'MainApp/config/peripheriques_audio.json'
FIRST_RUN = ROOT / 'settings/components/first_run.json'


def first_run_pending():
    """True until Quick setup has been shown once (it then opens only from its button)."""
    try:
        return not read(FIRST_RUN).get('quick_setup_shown', False)
    except (OSError, ValueError):
        return True


def mark_first_run_done():
    write(FIRST_RUN, {'quick_setup_shown': True})


def people_page():
    from settings_pages import catalog
    return dict(catalog(ROOT, 'General', None))['People']


def main_user(value):
    """(name of the main user's card, their voice profile or None) on the People page."""
    name = value['Identity']['user_name']
    card = value['People']['aliases'].get(name.casefold(), name)
    voice = next((row for row in value['Voices']['profiles'] if row['role'] != 'assistant'
                  and value['People']['aliases'].get(row['name'].casefold(), row['name']) == card), None)
    return card, voice


def check_recording(path):
    import soundfile
    try:
        seconds = soundfile.info(path).duration
    except Exception as error:
        raise ValueError('This file is not a readable recording: choose a WAV, FLAC, OGG or AIFF file.') from error
    if seconds < 2:
        raise ValueError('This recording is too short: at least 2 seconds, with this person speaking alone.')


def apply_person(name, recording):
    """Main user's name and voice, saved like the People page does (names, memories and modes follow)."""
    from identity_settings import refresh
    from reglages_utilisateurs import validate_people
    path = people_page()
    value = read(path)
    people, voices = value['People'], value['Voices']['profiles']
    card, voice = main_user(value)
    name = ' '.join(name.split())
    if not name:
        raise ValueError('Enter your name.')
    if name != card:
        if people['aliases'].get(name.casefold(), card) != card:
            raise ValueError('Each person needs a different name.')
        people['aliases'] = {spelling: name if target == card else target for spelling, target in people['aliases'].items()}
        people['aliases'].update({card.casefold(): name, name.casefold(): name})
        for key in ('person_texts', 'person_birth_dates'):
            people[key] = {name if person == card else person: text for person, text in people.get(key, {}).items()}
        people['person_texts'].setdefault(name, '')
    if recording:
        check_recording(recording)
        if voice is None:
            voice = {'name': name, 'role': 'adult', 'prompt': value['Identity']['primary_profile_key'], 'authorized': True, 'reference_files': []}
            voices.append(voice)
        if recording not in voice['reference_files']:
            voice['reference_files'].append(recording)
    validate_people(value)
    write(path, value)
    refresh(value['Identity'])


def apply_profile(software, address, model, key, microphone):
    """Write the chosen setup into the normal settings files (the same ones Settings edits).
    microphone: (source, device name, backend) from list_inputs, or None to keep the saved one."""
    from llm_auth import llm_key
    from local_engine import validate
    from online_credentials import save_key
    kind = SOFTWARE[software]
    model = model.strip().removeprefix('models/')
    if not model:
        raise ValueError('Choose a reply model first.')
    if kind == 'openai' or kind in API_KEY:
        if key.strip():
            save_key(API_KEY.get(kind, 'mio'), key)
        if kind in API_KEY and not llm_key(kind):
            raise ValueError('Enter the API key of your provider.')
    if kind == 'chatgpt_plan':
        from chatgpt_plan import invoke
        if not invoke('status').get('connected'):
            raise ValueError('Sign in to ChatGPT first.')
    llm = read(LLM_SETTINGS)
    before = dict(llm)
    llm.update(connection(kind, address), model=model)
    from context_budget import budgets_for  # the context comes with the model
    llm['context_length' if kind == 'lmstudio' else 'online_context_length'] = budgets_for(before, kind, model)['context']
    validate(llm)
    write(LLM_SETTINGS, llm)
    modules = read(MODULES)
    modules.update(local_llm_enabled=True, voice_input=True, speech_output=True)
    write(MODULES, modules)
    if microphone:
        audio = read(AUDIO_SETTINGS)
        audio['microphone_source'], audio['microphone_name_prefix'], audio['microphone_hostapi'] = microphone
        write(AUDIO_SETTINGS, audio)


def open_quick_setup(parent, on_saved=lambda: None, on_start=None):
    """Open the Quick setup window above ``parent``; ``on_saved`` runs after a successful save,
    ``on_start`` starts Mio (or reloads her when she is running)."""
    from i18n import tr
    from microphone_settings import chosen_input, list_inputs
    from settings_colors import apply_colors
    window = tk.Toplevel(parent)
    window.title(tr('Mio — Quick setup'))
    window.minsize(740, 1)  # the height follows the fields shown
    window.attributes('-topmost', True)
    window.mio_quick_setup = True  # kept in front of the chat with the settings
    saved = read(LLM_SETTINGS)
    engine = engine_kind(saved.get('engine', 'lmstudio'))
    software = tk.StringVar(window, value=next(name for name, value in SOFTWARE.items() if value == engine))
    address = tk.StringVar(window, value=base_address(saved.get('url', '')) or DEFAULT_BASE[engine])
    model = tk.StringVar(window, value=saved.get('model', ''))
    secret = tk.StringVar(window)
    try:
        inputs = list_inputs()
    except Exception:  # no sound system: the saved microphone is kept
        inputs = {}
    microphone = tk.StringVar(window, value=chosen_input(inputs, read(AUDIO_SETTINGS)))
    status = tk.StringVar(window)
    page = ttk.Frame(window, padding=16)
    status_line = ttk.Label(page, textvariable=status, wraplength=690, justify='left')

    def say(text):  # status messages follow the interface language
        status.set(tr(text))
        status_line.configure(foreground='#eef2ff')
    kind = lambda: SOFTWARE[software.get()]

    def field(parent, title, widget):
        ttk.Label(parent, text=title).pack(anchor='w', pady=(10, 2))
        widget.pack(fill='x')
        return widget

    page.pack(fill='both', expand=True)
    card, voice = main_user(read(people_page()))
    name = tk.StringVar(window, value=card)
    recording = tk.StringVar(window)  # full path of the file just chosen
    shown = tk.StringVar(window, value=str(len(voice['reference_files'])) + ' ' + tr('file(s)') if voice and voice['reference_files']
                         else tr('No recording: keyboard chat only.'))
    field(page, 'Your name', ttk.Entry(page, textvariable=name))
    voice_row = ttk.Frame(page)
    field(page, 'Recording of your voice — required to talk to Mio by voice', voice_row)

    def choose_recording():
        path = filedialog.askopenfilename(parent=window, title=tr('Add voice recognition files'),
                                          filetypes=[(tr('Audio files'), '*.wav *.flac *.ogg *.aiff *.aif')])
        if path:
            recording.set(str(Path(path).resolve()))
            shown.set(Path(path).name)
            say('Keep this file where it is: Mio reads it at each start.')
    ttk.Button(voice_row, text='Choose a file…', command=choose_recording).pack(side='left')
    ttk.Label(voice_row, textvariable=shown).pack(side='left', padx=10)
    ttk.Label(page, text='Without it, voice chat is impossible: Mio answers only the voices she knows, and you can only write to her '
              'with the keyboard. Expected: you speaking alone, without music or noise, 10 to 30 seconds (2 at least), '
              'in WAV, FLAC, OGG or AIFF. MP3 and M4A are not accepted.',
              wraplength=690, justify='left', foreground='#fbbf24').pack(anchor='w', pady=(4, 0))
    engines = field(page, 'Language model', AnchoredSectionMenu(page, textvariable=software, values=tuple(SOFTWARE), state='readonly'))
    # Only what the chosen engine needs is shown, in this place.
    needed = ttk.Frame(page)
    needed.pack(fill='x')
    address_row, key_row, sign_in_row = (ttk.Frame(needed) for _ in range(3))
    ttk.Frame(needed).pack()  # keeps the place at zero height when nothing is needed
    field(address_row, 'Server address (without /v1)', ttk.Entry(address_row, textvariable=address))
    field(key_row, 'API key (leave empty to keep the saved key)', ttk.Entry(key_row, textvariable=secret, show='•'))
    models = field(page, 'Reply model', AnchoredSectionMenu(page, textvariable=model, state='readonly'))
    ttk.Entry(page, textvariable=model).pack(fill='x', pady=(3, 0))
    field(page, 'Microphone', AnchoredSectionMenu(page, textvariable=microphone, values=tuple(inputs), state='readonly'))

    def engine_changed(event=None):
        chosen = kind()
        if event is not None:
            address.set(DEFAULT_BASE[chosen])
            secret.set('')  # a key belongs to one provider
            model.set(API_MODEL.get(chosen, ''))
            models.configure(values=())
        for row, wanted in ((address_row, chosen == 'openai'), (key_row, chosen == 'openai' or chosen in API_KEY),
                            (sign_in_row, chosen == 'chatgpt_plan')):
            row.pack_forget()
            if wanted:
                row.pack(fill='x')
        say('Press "Sign in to ChatGPT", then "Load available models".' if chosen == 'chatgpt_plan' else
            'Fill in this page, then press Start Mio.')
    engines.bind('<<ComboboxSelected>>', engine_changed)

    def background(work, done, failed):
        """Run work outside the window's thread, then hand its result back to the window."""
        def run():
            try:
                result, then = work(), done
            except Exception as error:
                result, then = str(error), failed
            try:
                window.after(0, lambda: window.winfo_exists() and then(result))
            except (RuntimeError, tk.TclError):
                pass  # window closed meanwhile
        threading.Thread(target=run, daemon=True, name='Mio-QuickSetup').start()

    def sign_in_chatgpt():
        say('A browser window opens: sign in to ChatGPT, then come back here.')

        def work():
            from chatgpt_plan import invoke
            return invoke('login')
        background(work, lambda result: status.set(tr('Signed in to ChatGPT') + (': ' + result['email'] if result.get('email') else '.')
                                                   + tr(' Now read the models.')), say)

    def load_models():
        chosen, key = kind(), secret.get().strip()
        config = {**connection(chosen, address.get()), 'model': model.get().strip() or '-'}
        from llm_auth import llm_key
        if chosen in API_KEY and not (key or llm_key(chosen)):
            say(NO_KEY)
            return
        say('Reading the available models…')

        def show(names):
            if kind() != chosen:
                return  # another engine was picked meanwhile
            models.configure(values=names)
            if names and model.get() not in names:
                model.set(names[0])
            say('Choose a reply model. Being listed does not guarantee free quota.' if names
                else 'The server answered but lists no model. Load one in LM Studio first.')

        def failed(detail):
            if kind() == chosen:
                status.set(tr('Could not list the ChatGPT models: sign in first. ') + detail if chosen == 'chatgpt_plan' else
                           tr('Could not list the models. Check the API key.') if chosen in API_KEY else
                           tr('Could not list the models. Check the address, the key, and that LM Studio is open with its server started.'))
        background(lambda: available_models(config, key), show, failed)

    def test_connection():
        chosen = kind()
        config = {**connection(chosen, address.get()), 'model': model.get().strip().removeprefix('models/')}
        key = secret.get().strip()
        say('Testing…')

        def show(result):
            if kind() == chosen:
                say(result[0])
                status_line.configure(foreground='#4ade80' if result[1] else '#ff5555')
        background(lambda: check_connection(config, key), show, say)

    def save():
        try:
            apply_person(name.get(), recording.get())
            apply_profile(software.get(), address.get(), model.get(), secret.get(), inputs.get(microphone.get()))
            secret.set('')
            on_saved()
            heard = (main_user(read(people_page()))[1] or {}).get('reference_files')
            say('Saved. Press Start. Mio Avatar connects automatically when it is open.' if heard else
                'Saved. Press Start. No recording of your voice: keyboard chat only.')
            return True
        except Exception as error:
            messagebox.showerror(tr('Quick setup'), tr(str(error)), parent=window)
            return False

    def start():
        if save():
            window.destroy()
            on_start()

    ttk.Button(sign_in_row, text='Sign in to ChatGPT', command=sign_in_chatgpt).pack(anchor='w', pady=(10, 0))
    buttons = ttk.Frame(page)
    buttons.pack(fill='x', pady=12)
    ttk.Button(buttons, text='Load available models', command=load_models).pack(side='left')
    ttk.Button(buttons, text='Test the connection', command=test_connection).pack(side='left', padx=(8, 0))
    ttk.Button(buttons, text='Save', command=save).pack(side='left', padx=8)
    if on_start:
        ttk.Button(buttons, text='Start Mio', command=start).pack(side='left')
    status_line.pack(fill='x')
    engine_changed()
    apply_colors(window)  # same colours as Settings; also translates the texts
    return window
