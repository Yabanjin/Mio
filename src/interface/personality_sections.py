"""Guided editor for the main personality text: four plain sections, one file.

The main profile (MainApp/prompt/<main>.txt) stays a single text file, the only source of truth.
Sections are separated by simple heading lines such as "[Tone]", which the model reads as ordinary text.
A file without headings opens entirely in the first section; nothing is lost or rewritten until saved.
"""
import re
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from i18n import tr

# (heading written in the file, title shown, explanation, example)
SECTIONS = (
    ('Character', 'Character — who Mio is',
     'Describe her personality in a few plain sentences: temperament, what she likes, how she feels about you.',
     'Example: “Proud and stubborn; she cares a lot about you but rarely admits it.”'),
    ('Tone', 'Tone — how she talks',
     'Describe the tone instead of writing sample sentences: language models copy written examples word for word '
     'and then repeat them at every reply. Ask for new words each time.',
     'Example: “Teases and grumbles a little, never gushes or flatters, finds new words each time.”'),
    ('Limits', 'Limits — what she never does',
     'List what she must avoid. Short, clear rules work best.',
     'Example: “No pet names. No physical contact described.”'),
    ('Style', 'Style — length and languages',
     'Reply length, languages, small habits of speech.',
     'Example: “Two to four sentences unless asked for details.”'),
)
HEADING = re.compile(r'^\[(' + '|'.join(key for key, *_ in SECTIONS) + r')\]\s*$', re.M)


def parse(text):
    """{section: text}. Text before any heading (or a file without headings) goes to the first section."""
    parts = {key: '' for key, *_ in SECTIONS}
    pieces = HEADING.split(text)
    parts[SECTIONS[0][0]] = pieces[0].strip()
    for key, body in zip(pieces[1::2], pieces[2::2]):
        parts[key] = (parts[key] + '\n\n' + body.strip()).strip() if parts[key] else body.strip()
    return parts


def compose(parts):
    """Single file text; empty sections are left out."""
    blocks = ['[' + key + ']\n' + parts.get(key, '').strip() for key, *_ in SECTIONS if parts.get(key, '').strip()]
    return '\n\n'.join(blocks) + ('\n' if blocks else '')


class SectionsEditor(ttk.Frame):
    """Four labelled text boxes; get() returns the composed file text, like a Text widget would."""

    def __init__(self, parent, text):
        super().__init__(parent)
        self.boxes = {}
        self.original = text
        values = parse(text)
        self.initial = dict(values)
        for key, title, explanation, example in SECTIONS:
            ttk.Label(self, text=tr(title), font=('Segoe UI', 11, 'bold')).pack(anchor='w', pady=(10, 0))
            ttk.Label(self, text=tr(explanation) + '\n' + tr(example), wraplength=840, foreground='#64748b',
                      justify='left').pack(anchor='w', fill='x')
            box = ScrolledText(self, wrap='word', width=1, height=5, undo=True, font=('Segoe UI', 13))
            box.pack(fill='x', expand=True, pady=(2, 0))
            box.insert('1.0', values[key])
            self.boxes[key] = box

    def get(self, *_ignored):
        current = {key: box.get('1.0', 'end-1c') for key, box in self.boxes.items()}
        # Untouched: give back the file exactly as it was (no "unsaved changes" prompt, no reformatting).
        if all(current[key].strip() == self.initial[key].strip() for key in current):
            return self.original
        return compose(current)

    def bind(self, sequence=None, func=None, add=None):
        for box in self.boxes.values():
            box.bind(sequence, func, add)
