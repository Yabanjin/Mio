"""Remove decorative emoji from generated replies, preserving words and VRM tags."""
import re

_EMOJI = re.compile(
    r"[\U0001F000-\U0001FAFF\u2600-\u27BF"
    r"\u231A\u231B\u23E9-\u23F3\u23F8-\u23FA\u2B50\u2B55\u3030\u303D\u3297\u3299]"
)
_KEYCAP = re.compile(r"[0-9#*]\ufe0f?\u20e3")
_COMPONENT = re.compile(r"[\ufe0e\ufe0f\u200d\U000E0020-\U000E007F]")

def without_emoji(text):
    text = _KEYCAP.sub('', text)
    text = _EMOJI.sub('', text)
    return _COMPONENT.sub('', text)


class LeadingActionFilter:
    """Drop what opens a streamed reply between stars (user decisions, 6 Dec 2026): an *action* or a **bold**
    passage (Qwen copies an outfit-list line there). Several such openings in a row are all dropped.
    Speech starts on the text; chat, avatar and archive never receive them. Later *actions* and **bold** stay."""

    MAX_ACTION_CHARS = 160

    def __init__(self):
        self.buffer = ''
        self.held = ''  # dropped openings, given back only if the reply has nothing else
        self.done = False

    def feed(self, chunk):
        if self.done:
            return chunk
        self.buffer += chunk
        while True:
            text = self.buffer.lstrip()
            if not text:
                return ''
            if self.held:
                # After a dropped opening, punctuation left in front (", ; :") goes with it.
                text = text.lstrip(' ,;:')
                if not text:
                    return ''
            if not text.startswith('*'):
                return self._release(text if self.held else self.buffer)
            if text in ('*', '**'):
                return ''  # wait: action or bold marker
            marker = '**' if text.startswith('**') else '*'
            end = text.find(marker, len(marker))
            if end < 0:
                # Unclosed: keep waiting, unless it is clearly not a short opening.
                return self._release(self.buffer) if len(text) > self.MAX_ACTION_CHARS + 4 else ''
            if end - len(marker) > self.MAX_ACTION_CHARS:
                return self._release(self.buffer)
            self.held += text[:end + len(marker)]
            self.buffer = text[end + len(marker):]
            if not self.buffer.strip():
                return ''  # closed; wait for what follows

    def flush(self):
        """End of stream: what is still held is released. A reply made only of such openings keeps them,
        so it is not turned into an empty reply (which would be reported as an error)."""
        if self.done:
            return ''
        self.done = True
        return self.buffer if self.buffer.strip() else self.held + self.buffer

    def _release(self, text):
        self.done = True
        self.buffer = ''
        return text


COMMAND_LABEL = re.compile(r'[ \t]*\*?\[\s*[A-Za-zÀ-ÿ ]{2,20}\s*:[^\]\n]{0,200}\]\*?')


def without_command_labels(text):
    """Chat and history: drop made-up command labels such as *[Action: "je fais la belle"]* (6 Dec 2026).
    The avatar still reacts: attitudes are detected on the raw reply. Speech already drops brackets."""
    cleaned = COMMAND_LABEL.sub('', text)
    return re.sub(r'\n{3,}', '\n\n', cleaned).strip() or text


def without_history_tags(text):
    """Remove echoed archive tags only, preserving the enclosed response text."""
    names = ('chat_history', 'past_chat_message', 'memories', 'memory')
    # Strip only schema metadata in echoed archive records, never ordinary prose.
    if re.search(r'</?(?:chat_history|past_chat_message|memories|memory)\b', text, re.I):
        text = re.sub(r'(?m)^[ \t]*(?:Message:[ \t]*\d+|Speaker:[^\r\n]*|Period:[ \t]*(?:morning|afternoon|night))[ \t]*\r?\n?', '', text)
        text = re.sub(r'(?m)^[ \t]*Past content:[ \t]*', '', text)
    text = re.sub(r'</?(?:' + '|'.join(names) + r')\s*>', '', text, flags=re.IGNORECASE)
    tags = tuple('<' + slash + name + '>' for name in names for slash in ('', '/'))
    lowered = text.lower()
    for tag in tags:
        for size in range(len(tag) - 1, 0, -1):
            if lowered.endswith(tag[:size]):
                return text[:-size]
    return text



def without_bracket_passages(text):
    """Remove square-bracket contents, nested tags and unfinished stream tails."""
    text = without_history_tags(text)
    result = []
    depth = 0
    for character in text:
        if character == '[':
            if depth == 0:
                result.append(' ')
            depth += 1
        elif character == ']':
            if depth:
                depth -= 1
            else:
                result.append(' ')
        elif depth == 0:
            result.append(character)
    return re.sub(r'[ \t]{2,}', ' ', ''.join(result)).strip()
