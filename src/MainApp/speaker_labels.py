"""Internal speaker labels, removed from the replies kept in the history."""
import re


def without_speaker_label(text, speaker):
    """Remove standalone speaker metadata lines, preserving ordinary bracketed text."""
    return re.sub(r'(?m)^[ \t]*\[' + re.escape(speaker) + r'\][ \t]*(?:\r?\n|$)', '', text, flags=re.I).strip()
