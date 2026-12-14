"""Says in plain words why Mio does not start, and opens the page where it is corrected.

The exact cause is read in the logs written by this start (services, then Mio's engine). When no known cause
matches, the technical line is shown as it is: a failure is never reported without its reason.
"""
import re
import tkinter as tk
from tkinter import ttk

from i18n import tr
from chat_base import ENGINE_STARTED
from settings_store import ROOT

MODEL = ('LLM', 'llm.json')
CARDS = ('Advanced', 'graphics-cards.json')
CAMERA = ('Face recognition', 'camera.json')
MICROPHONE = ('Voice capture', 'microphone-setup.json')
MODULES = ('General', 'modules.json')
# (what the log says, plain explanation, page that corrects it), most precise first
CAUSES = (
    (r'API key refused|401|403 Client|key was refused', 'The key of Mio’s engine is missing or refused. Enter it again on her page.', MODEL),
    (r'Not signed in to ChatGPT|Sign in to ChatGPT|ChatGPT plan (?:bridge|helper)', 'The ChatGPT account is not connected. Sign in again on Mio’s page.', MODEL),
    (r'LM Studio loaded a context of', 'LM Studio loaded the model with a smaller context than the one set for Mio. Increase it in LM Studio (Load tab), or lower it on Mio’s page.', MODEL),
    (r'LM Studio model missing|Model not available|exact name of a model', 'The model chosen for Mio was not found. Choose one that exists on her page.', MODEL),
    (r'Server unreachable at|Start program not found|Mio’s engine (?:did not start|took too long)|Local engine not ready|Language model is not ready|The language model did not|Loading the language model|LM Studio did not open|LM Studio is not installed|LM Studio is not reachable|lms\.exe', 'Mio’s engine does not answer. Check that its program is open and that the address is right.', MODEL),
    (r'Context size|context of the model is smaller', 'The context size of the model is too small or too large.', MODEL),
    (r'graphics card setup|graphics card that is not available|out of memory|CUDA|reranker requested|gpu_uuid|GPU UUID', 'A service could not use its graphics card: not chosen, or not enough memory left. Click “Use the recommended setup”, or close the programs using the card.', CARDS),
    (r'Camera address does not answer|Agent DVR|CodeProject', 'The camera or the face recognition does not answer. Check the addresses and that both programs are open, or turn the camera off in General › Modules.', CAMERA),
    (r'[Vv]oice [Cc]hanger', 'The voice changer did not start. You can turn it off in General › Modules: Mio then speaks with the basic voice.', MODULES),
    (r'External voice server', 'Your external voice server does not answer. Check its address, or choose “melo” in Mio’s voice.', ('Advanced', 'voice_engine.json')),
    (r'is already in use', 'Another program uses an address Mio needs. Close it, or restart the computer, then start again.', None),
    (r'Reinstall Mio|Python not found', 'A part of Mio is missing. Run the Mio installer again: your settings are kept.', None),
    (r'Melo|Loading: voice', 'Mio’s voice did not finish loading. Its graphics card may be full or not chosen.', CARDS),
    (r'Whisper|Loading: transcription', 'The transcription did not finish loading. Its graphics card may be full or not chosen.', CARDS),
    (r'Input not found or ambiguous|No default Windows input|Choose a microphone|Error opening InputStream|PortAudio|Microphone source', 'The chosen microphone was not found. Plug it in, or choose another one.', MICROPHONE),
    (r'Wake commands must be distinct|_phrases: |No sentence set for the voice command', 'A voice command has no words, or two commands use the same ones. Each command needs its own words.', ('Voice capture', 'voice-words.json')),
    (r'personality text.* is empty', 'A personality text is empty.', ('LLM', 'personality')),
    (r'birth date|4 people at most|Each spelling|Spellings must|Name too long|The note about|Each person needs', 'A card of the People page is not valid.', ('General', 'people.json')),
    (r'Vosk', 'The voice command listener stopped. Start Mio again; if it happens again, restart the computer.', None),
    (r'Another Mio session is running|Mio is already running', 'Mio is already running in another window. Close it first.', None),
    (r'timed out|Timeout|startup timeout', 'A service took too long to start. Start again; if it happens again, check the graphics cards.', CARDS),
)


def explain(text):
    """(plain sentence, page or None) for a technical message."""
    for pattern, plain, page in CAUSES:
        if re.search(pattern, text, re.I):
            return plain, page
    return 'Mio stopped because of an unexpected error. The line below says which one.', None


def tail(path, size=200_000):
    try:
        with open(path, 'rb') as stream:
            stream.seek(0, 2)
            stream.seek(max(0, stream.tell() - size))
            return stream.read().decode('utf-8', errors='replace')
    except OSError:
        return ''


def last_error(text):
    """Last exception of a Python log: its message, with its type when it says nothing by itself."""
    found = re.findall(r'(?m)^(?:[\w.]+\.)?(\w+(?:Error|Exception|Timeout|Unavailable|Exceeded)): (.+)$', text)
    if not found:
        return ''
    kind, message = found[-1]
    message = message.strip()
    return message if kind in ('RuntimeError', 'ValueError', 'FileNotFoundError', 'OSError') else f'{kind}: {message}'


def engine_reason(fallback=''):
    """Why Mio's engine stopped: last exception since it was launched."""
    text = tail(ROOT / 'logs/details/mainapp.log')
    return last_error(text.rsplit(ENGINE_STARTED, 1)[-1]) or fallback


class ProblemDialog(tk.Toplevel):
    """One ordinary window: what is wrong, the technical detail, and buttons that act on it."""

    def __init__(self, parent, title, text, detail='', buttons=()):
        super().__init__(parent)
        self.answer = None
        self.title(tr(title))
        self.transient(parent)
        self.attributes('-topmost', True)
        frame = ttk.Frame(self, padding=16)
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text=tr(title), font=('Segoe UI', 12, 'bold'), foreground='#ff5555').pack(anchor='w')
        ttk.Label(frame, text=text, wraplength=560, justify='left', font=('Segoe UI', 10)).pack(anchor='w', fill='x', pady=(8, 4))
        if detail:
            ttk.Label(frame, text=tr('Detail: ') + detail, wraplength=560, justify='left', foreground='#94a3b8').pack(anchor='w', fill='x', pady=(4, 8))
        row = ttk.Frame(frame)
        row.pack(anchor='e', pady=(8, 0))
        for key, label in (*buttons, (None, 'Close')):
            ttk.Button(row, text=tr(label), command=lambda key=key: self.choose(key)).pack(side='left', padx=(8, 0))
        self.protocol('WM_DELETE_WINDOW', lambda: self.choose(None))
        from settings_colors import apply_colors
        apply_colors(self)

    def choose(self, key):
        self.answer = key
        self.destroy()


def ask(parent, title, text, detail='', buttons=()):
    """Shows the window and returns the key of the clicked button (None = closed)."""
    dialog = ProblemDialog(parent, title, text, detail, buttons)
    parent.wait_window(dialog)
    return dialog.answer


def report(parent, reason, open_page):
    """A start that failed: plain cause, exact detail, and the page to correct it."""
    plain, page = explain(reason)
    buttons = ((('page', 'Open the page to correct it'),) if page else ()) + (('logs', 'Open the logs'),)
    answer = ask(parent, 'Mio could not start', tr(plain), tr(reason)[:600], buttons)
    if answer == 'page':
        open_page(*page)
    elif answer == 'logs':
        import os
        os.startfile(str(ROOT / 'logs'))
