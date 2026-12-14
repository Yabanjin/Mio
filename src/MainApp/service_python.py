"""Choose the Python interpreter that runs a helper service.

Mio can be installed in two ways:

* one-click installation: every service shares a single Python environment.
  The launcher publishes its interpreter in the ``MIO_PYTHON`` environment
  variable;
* developer installation: each service folder has its own ``env`` folder
  (``<service>/env/Scripts/python.exe``).

Helper processes (Vosk, Silero VAD, SpeechBrain, WebRTC echo cancellation,
the memory reranker, the ChatGPT plan bridge) call :func:`service_python` so
the same code works with both layouts.
"""
import os
import sys
from pathlib import Path


def service_python(service_dir):
    """Return the interpreter for the service stored in ``service_dir``.

    Order of preference:
    1. the service's own environment, when it exists (developer layout);
    2. the shared interpreter announced by the launcher (``MIO_PYTHON``);
    3. the interpreter running the current process.
    """
    own = Path(service_dir) / 'env' / 'Scripts' / 'python.exe'
    if own.is_file():
        return str(own)
    shared = os.environ.get('MIO_PYTHON', '').strip()
    if shared and Path(shared).is_file():
        return shared
    return sys.executable
