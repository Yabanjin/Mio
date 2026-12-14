"""Bridge to Mio's own Sign in with ChatGPT helper. No API fallback."""
import json
import subprocess
from pathlib import Path
from service_python import service_python


def invoke(action, **payload):
    folder = Path(__file__).resolve().parents[1] / 'ChatGPTPlan'
    python = Path(service_python(folder))
    if not python.is_file():
        raise ValueError('ChatGPT plan helper is not installed.')
    try:
        result = subprocess.run([str(python), str(folder / 'client.py'), action],
                                input=json.dumps(payload), capture_output=True, text=True,
                                encoding='utf-8', timeout=360 if action == 'login' else 150,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        value = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise ValueError('ChatGPT connection failed or timed out. Open its settings to reconnect.') from None
    if not value.get('ok'):
        raise ValueError(value.get('error', 'ChatGPT connection failed.'))
    return value
