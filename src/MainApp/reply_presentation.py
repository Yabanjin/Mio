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
