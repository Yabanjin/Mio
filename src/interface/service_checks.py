"""Small, side-effect-free checks used before and during startup.

None of these functions starts a program: they only look at a port or an
HTTP address and answer quickly (short timeouts).
"""
import json
import socket
from urllib.error import URLError
from urllib.request import urlopen


def listening(port):
    """True when something already accepts connections on 127.0.0.1:``port``."""
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=0.4):
            return True
    except OSError:
        return False


def health(url):
    """JSON body returned by a service's /health address, or None if unavailable."""
    try:
        with urlopen(url, timeout=2) as response:
            return json.load(response)
    except (URLError, TimeoutError, OSError, ValueError):
        return None


def endpoint_available(url):
    """True when the HTTP address answers with a 2xx status (local or remote)."""
    try:
        with urlopen(url, timeout=3) as response:
            return 200 <= response.status < 300
    except (URLError, TimeoutError, OSError, ValueError):
        return False


