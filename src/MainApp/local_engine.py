"""Configurable local OpenAI-compatible engine; no model-specific launcher names."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import ctypes
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / 'settings/components/llm.json'
READY = ROOT / 'logs/local-engine-ready.json'
OWNED = ROOT / 'logs/local-engine-process.json'
HIDDEN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

def process_handle(pid):
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.OpenProcess.restype = ctypes.c_void_p
    api.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    api.GetProcessTimes.argtypes = [ctypes.c_void_p, *([ctypes.POINTER(ctypes.c_ulonglong)] * 4)]
    api.CloseHandle.argtypes = [ctypes.c_void_p]
    api.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    handle = api.OpenProcess(0x1001, False, pid)
    if not handle:
        return api, None, None
    times = [ctypes.c_ulonglong() for _ in range(4)]
    if not api.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
        api.CloseHandle(handle)
        raise OSError('The process of the local engine could not be checked.')
    return api, handle, times[0].value

def stop_owned():
    if not OWNED.exists():
        return False
    owned = json.loads(OWNED.read_text(encoding='utf-8'))
    api, handle, created = process_handle(owned['pid'])
    try:
        if handle and created == owned['created']:
            if not api.TerminateProcess(handle, 0):
                raise OSError('The local engine did not confirm its stop.')
            OWNED.unlink(missing_ok=True)
            return True
    finally:
        if handle:
            api.CloseHandle(handle)
    OWNED.unlink(missing_ok=True)
    return False

def settings():
    return json.loads(CONFIG.read_text(encoding='utf-8-sig'))

def sdk_host(config):
    parsed = urlsplit(config['url'])
    if parsed.scheme != 'http' or parsed.path != '/v1/chat/completions':
        raise ValueError('LM Studio needs a direct HTTP address ending with /v1/chat/completions.')
    return parsed.netloc

def validate(config):
    for key in ('url', 'health_url'):
        parsed = urlsplit(config[key])
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError(('HTTP(S) address required: ' + str(key)))
    if not config.get('model', '').strip():
        raise ValueError('Choose the exact name of a model offered by the server.')
    if config.get('engine') not in ('lmstudio', 'ollama', 'koboldcpp', 'openai', 'chatgpt_plan', 'gemini_api', 'openai_api', 'anthropic_api', 'openrouter_api', 'opencode_api'):  # ollama/koboldcpp: external
        raise ValueError('Unknown type of engine.')
    if 'arguments' in config and not isinstance(config.get('arguments'), list) or any(not isinstance(a, str) for a in config['arguments']):
        raise ValueError('Arguments: JSON list of texts expected.')
    from llm_effort import validate as validate_effort
    validate_effort(config)
    from context_budget import prompt_allocation, ONLINE_CAP
    if not 512 <= config.get('context_length', 0) <= ONLINE_CAP:  # same maximum as the online engines
        raise ValueError(f'Context size: whole number, {ONLINE_CAP} tokens at most.')
    online = config['engine'] != 'lmstudio'
    if online and (type(config.get('online_context_length')) is not int or not 512 <= config['online_context_length'] <= ONLINE_CAP):
        raise ValueError(f'Context size: whole number, {ONLINE_CAP} tokens at most.')
    context = config['online_context_length'] if online else config['context_length']
    allocation = prompt_allocation('local', config['model'], context)
    minimum = allocation['reserved'] + allocation['prompt_max_tokens']
    if context < minimum:
        raise ValueError(f'Context size: at least {minimum} tokens; below that Mio’s personality and rules do not fit.')

def request(url, payload=None, timeout=5, kind=None):
    from llm_auth import llm_headers  # API key of Gemini / OpenAI / an online server; none for local engines
    req = Request(url, data=None if payload is None else json.dumps(payload).encode(),
                  headers={'Content-Type': 'application/json', **llm_headers(kind)})
    with urlopen(req, timeout=timeout) as response:
        return json.load(response)

def model_ready(data, model):
    # Gemini lists its models as "models/<name>"; requests use the bare name.
    bare = lambda name: str(name or '').removeprefix('models/')
    return any(bare(row.get('id')) == bare(model) and row.get('state', 'loaded') == 'loaded'
               for row in data.get('data', []))

def ready(config):
    try:
        return model_ready(request(config['health_url']), config['model'])
    except (OSError, ValueError):
        return False

def bridge_command(config):
    """ChatGPT plan engine: Mio's own local OpenAI-compatible bridge (ChatGPTPlan/openai_bridge.py)."""
    folder = ROOT / 'ChatGPTPlan'
    from service_python import service_python
    python = Path(service_python(folder))
    if not python.is_file():
        raise ValueError('ChatGPT plan helper is not installed.')
    parsed = urlsplit(config['url'])
    if parsed.hostname not in ('127.0.0.1', 'localhost') or not parsed.port:
        raise ValueError('ChatGPT plan: the chat address must be http://127.0.0.1:<port>/v1/chat/completions.')
    return [str(python), str(folder / 'openai_bridge.py'), str(parsed.port), config['model']]

def command(config):
    if config['engine'] == 'chatgpt_plan':
        return bridge_command(config)
    executable = Path(os.path.expandvars(config.get('executable') or '%USERPROFILE%/.lmstudio/bin/lms.exe'))
    if not executable.is_absolute():
        executable = ROOT / executable
    if not executable.is_file():
        raise ValueError('Start program not found: ' + str(executable))
    replacements = {'model': config['model'], 'model_file': config.get('model_file', ''),
                    'context': str(config['context_length'])}
    args = []
    for arg in (config.get('arguments') or ['server', 'start']):
        for key, value in replacements.items():
            arg = arg.replace('{' + key + '}', value)
        args.append(arg)
    return [str(executable), *args]

def use_lm_studio(config):
    """LM Studio open and minimized, its local server started, Mio's model loaded."""
    from windows_processes import LmStudio
    with LmStudio() as app:
        app.open()
        subprocess.run(command(config), check=True, creationflags=HIDDEN, timeout=90)
        time.sleep(2)  # Let the server settle before loading the model.
        load_model(config)


def suits(model, config):
    """True when this loaded model has the graphics card and the context size chosen for Mio."""
    expected, gpu = config.get('gpu') or {}, model.get_load_config().gpu
    right_card = not expected or (gpu is not None and ('mainGpu' not in expected or gpu.main_gpu == expected['mainGpu'])
                                  and set(expected.get('disabledGpus', [])).issubset(gpu.disabled_gpus or []))
    return right_card, model.get_context_length()


def load_model(config):
    """Load Mio's model in LM Studio; one already loaded as wanted is kept. Her previous model is released first."""
    import lmstudio as lms
    previous = json.loads(READY.read_text(encoding='utf-8')) if READY.exists() else {}
    with lms.Client(sdk_host(config)) as client:
        matches = [m for m in client.llm.list_downloaded() if m.model_key.casefold() == config['model'].casefold()]
        if len(matches) != 1:
            raise ValueError('LM Studio model missing or ambiguous: ' + str(config['model']))
        for model in client.llm.list_loaded():
            if model.identifier == config['model']:
                right_card, context = suits(model, config)
                if right_card and context >= config['context_length']:
                    return
                model.unload()
            elif previous.get('engine') == 'lmstudio' and model.identifier == previous.get('model'):
                model.unload()
        # Only the card choice is imposed by Mio; every other load setting (GPU layers, Flash Attention,
        # K/V cache, loaded context...) comes from the model's Load settings saved in LM Studio.
        model = client.llm.load_new_instance(matches[0].model_key, instance_identifier=config['model'],
                                             config={'gpu': config['gpu']} if config.get('gpu') else {})
        right_card, context = suits(model, config)
        if not right_card:
            model.unload()
            raise RuntimeError('The requested graphics card setup was not confirmed.')
        if context < config['context_length']:
            model.unload()
            raise RuntimeError('LM Studio loaded a context of ' + str(context) + ' tokens, smaller than the ' + str(config["context_length"]) + ' tokens set for Mio. Increase Context Length in the Load tab of the model (LM Studio), or lower the context size on Mio’s page.')


def remember(config):
    """Mio's model in use: unloaded when she shuts down."""
    READY.parent.mkdir(exist_ok=True)
    READY.write_text(json.dumps(config, ensure_ascii=False), encoding='utf-8')


def models(config):
    """What LM Studio has: every downloaded model, and those loaded now (its web address only lists the loaded ones)."""
    import lmstudio as lms
    with lms.Client(sdk_host(config)) as client:
        return {'downloaded': [m.model_key for m in client.llm.list_downloaded()],
                'loaded': [m.identifier for m in client.llm.list_loaded()]}


def start():
    config = settings()
    validate(config)
    READY.parent.mkdir(exist_ok=True)
    engine = config['engine']
    # LM Studio: Mio starts its server and loads the model in the background (lms.exe, found by itself).
    # ChatGPT plan: Mio starts its own local bridge. Any other server (Ollama, KoboldCpp, an online API...)
    # is run by the user: Mio starts nothing and only connects to its address.
    if engine == 'lmstudio':
        use_lm_studio(config)
    elif engine == 'chatgpt_plan':
        try:
            request(config['health_url'])
            reachable = True
        except (OSError, ValueError):
            reachable = False
        if not reachable:
            output = (ROOT / 'logs/local-engine-process.log').open('a', encoding='utf-8')
            process = subprocess.Popen(command(config), cwd=str(ROOT / 'ChatGPTPlan'), stdin=subprocess.DEVNULL,
                                       stdout=output, stderr=subprocess.STDOUT, creationflags=HIDDEN)
            output.close()
            api, handle, created = process_handle(process.pid)
            if not handle:
                raise RuntimeError('ChatGPT plan bridge stopped immediately.')
            api.CloseHandle(handle)
            OWNED.write_text(json.dumps({'pid': process.pid, 'created': created}), encoding='utf-8')
    # An online or external server answers at once, or Mio starts without it and says it in the chat.
    deadline = time.monotonic() + (180 if engine in ('lmstudio', 'chatgpt_plan') else 15)
    if engine not in ('lmstudio', 'chatgpt_plan'):
        # External server: started by the user; wait for it, then say clearly if it does not answer.
        while True:
            try:
                request(config['health_url'])
                break
            except (OSError, ValueError) as error:
                if getattr(error, 'code', None) in (401, 403):
                    raise RuntimeError('API key refused or missing: save it in Customize › LLM › Mio’s language model.') from None
                if time.monotonic() > deadline:
                    raise RuntimeError('Server unreachable at ' + config['url'].split('/v1/')[0]
                                       + ': start your language model server first, or check the address in Customize › LLM.')
                time.sleep(1)
    if engine == 'chatgpt_plan':
        while True:
            try:
                rows = request(config['health_url']).get('data', [])
                break
            except (OSError, ValueError):
                if time.monotonic() > deadline:
                    raise RuntimeError('ChatGPT plan bridge did not start.')
                time.sleep(0.5)
        if not any(row.get('state') == 'loaded' for row in rows):
            raise RuntimeError('Not signed in to ChatGPT. Open Customize › LLM › Mio’s language model and click “Sign in to ChatGPT”.')
    while not ready(config):
        if time.monotonic() > deadline:
            raise RuntimeError(('Model not available: ' + str(config['model']) + ' on ' + str(config['health_url'])))
        time.sleep(1)
    remember(config)
    print('Engine ready: ' + config['engine'] + ' / ' + config['model'], flush=True)

def unload():
    config = json.loads(READY.read_text(encoding='utf-8')) if READY.exists() else settings()
    if config['engine'] == 'lmstudio':
        import lmstudio as lms
        with lms.Client(sdk_host(config)) as client:
            for model in client.llm.list_loaded():
                if model.identifier == config['model']:
                    model.unload()
    else:
        if not stop_owned():
            raise RuntimeError('Unload this model in its own program; Mio did not start this server.')

def stop():
    """Release Mio's model or the local bridge she started."""
    if READY.exists():
        config = json.loads(READY.read_text(encoding='utf-8'))
        if config['engine'] == 'lmstudio' and ready(config):
            try:
                unload()
            except OSError:
                pass  # The server may already have stopped.
    stop_owned()


def answer(action):
    """For the settings window: the configuration shown there comes on the input, one JSON line goes out."""
    config = json.loads(sys.stdin.buffer.read())
    try:
        if action == 'load':
            use_lm_studio(config)
            remember(config)
        print('\n' + json.dumps(models(config)))
    except Exception as error:
        print('\n' + json.dumps({'error': (str(error) or type(error).__name__).splitlines()[0][:300]}))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] in ('models', 'load'):
        answer(sys.argv[1])
    elif len(sys.argv) > 1 and sys.argv[1] == 'stop':
        stop()
    elif len(sys.argv) > 1 and sys.argv[1] == 'unload':
        unload()
    else:
        start()
