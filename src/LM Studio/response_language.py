"""Check generated text before any part of it is queued for speech."""

import sys as _identity_sys
from pathlib import Path as _IdentityPath
_identity_sys.path.insert(0, str(_IdentityPath(__file__).resolve().parent.parent / 'MainApp'))
from identity_settings import PRIMARY_MODE, IDENTITY
import json
import re
import logging
from log_policy import excerpt
from pathlib import Path

from langid.langid import LanguageIdentifier, model


def optional_temperature(value):
    """Temperature sent with Mio's conversation requests, or None to send none.

    Empty (None): the server's own setting applies (for example LM Studio's
    Inference tab). A number is useful for online APIs, which have no settings
    screen and otherwise use their provider default (often 1.0).
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, str):  # typed in the Settings window, comma accepted
        try:
            value = float(value.strip().replace(',', '.'))
        except ValueError:
            value = None
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 2:
        raise ValueError('temperature: leave empty (server setting) or enter a number from 0 to 2.')
    return float(value)


def optional_repeat_penalty(value):
    """Repeat penalty sent only with Mio's local conversation replies, or None to send none.

    Empty (None): the server's own setting applies. 1.0 means no penalty; 1.2 cut copying of
    past replies by about three on 6 Dec 2026 tests. Memory extraction, summaries and journal
    never receive it: they must quote messages word for word.
    """
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, str):  # typed in the Settings window, comma accepted
        try:
            value = float(value.strip().replace(',', '.'))
        except ValueError:
            value = None
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)) or not 1 <= value <= 2:
        raise ValueError('repeat_penalty: leave empty (server setting) or enter a number from 1 to 2.')
    return float(value)


CHILD_LANGUAGES = {'fr': 'French', 'en': 'English', 'ja': 'Japanese'}
JAPANESE = re.compile(r'[\u3040-\u30ff\u3400-\u9fff]')


def profile_languages(config, role):
    """Languages ticked for the 'main' or 'adult' profile on its Personality page."""
    return list(config.get('mode_languages', {}).get(role) or config['allowed'])


def people_names():
    """Names that never count as a language: the person cards, the main user and the assistants. None is written here."""
    from identity_settings import assistant_name, person_aliases
    names = {assistant_name(), 'Mio', 'ミオ', 'ミイオ', IDENTITY['user_name'], *IDENTITY['principal_names'],
             *IDENTITY['reply_name_replacements'].values(), *person_aliases().values()}
    return sorted((name for name in names if name.strip()), key=len, reverse=True)


class ResponseLanguageGuard:
    def __init__(self):
        self.config = json.loads((Path(__file__).resolve().parent.parent / "MainApp" / "config" / "langues_reponse.json")
                                 .read_text(encoding="utf-8-sig"))
        self.names = people_names()
        self.allowed = set(self.config["allowed"])
        # Child mode answers in one language chosen in Settings (Personality > When a child is present).
        self.child_language = self.config.get("child_reply_language", "fr")
        if self.child_language not in CHILD_LANGUAGES or self.child_language not in self.allowed:
            raise ValueError('child_reply_language: fr, en or ja, among the allowed languages.')
        self.terms = {term.casefold() for term in (*self.config["isolated_terms"], *self.names)}
        # Keep all detector languages: restricting it to allowed languages would
        # force Spanish and other forbidden languages into an allowed label.
        self.detector = LanguageIdentifier.from_modelstring(model, norm_probs=True)

    def languages(self, mode):
        """Language codes allowed in a mode, the preferred one first."""
        if mode == 'Child':
            return [self.child_language]
        return [code for code in profile_languages(self.config, 'adult' if mode == 'Adult' else 'main') if code in self.allowed]

    def latin_language(self, text, fallback="French"):
        """Choose a Latin voice without assigning a short English span to JP."""
        for name in self.names:
            text = re.sub(re.escape(name), " ", text, flags=re.IGNORECASE)
        words = set(re.findall(r"[^\W\d_]+", text.casefold()))
        markers = self.config.get("latin_language_markers", {})
        votes = {code: len(words & set(markers.get(code, []))) for code in ("fr", "en")}
        if votes["fr"] != votes["en"]:
            return "French" if votes["fr"] > votes["en"] else "English"
        if sum(c.isalpha() for c in text) >= self.config["short_detection_letters"]:
            language, confidence = self.detector.classify(text)
            if language in {"fr", "en"} and confidence >= self.config["min_rejection_confidence"]:
                return {"fr": "French", "en": "English"}[language]
        return fallback if fallback in {"French", "English"} else "French"

    def rejected_language(self, text, target_language=None, french_only=False, mode=None):
        # Ingredient lines and short headings need their surrounding context.
        # A line such as "2 œufs" must never veto an otherwise French recipe.
        japanese_pattern = r"[\u3040-\u30ff\u3400-\u9fff]+"
        mode = "Child" if french_only else (mode or PRIMARY_MODE)
        allowed = set(self.languages(mode))
        if not allowed:
            raise ValueError(('No common language between the allowed languages and those of the mode ' + str(mode)))
        if "ja" not in allowed:
            for name in self.names:
                if JAPANESE.search(name):
                    text = text.replace(name, "")
        if "ja" not in allowed and re.search(japanese_pattern, text):
            return "ja"
        if re.search(r"[\u0400-\u052f\u0600-\u06ff\uac00-\ud7af]", text):
            return "unsupported_script"
        contexts = [re.sub(japanese_pattern, " ", text),
                    "".join(re.findall(japanese_pattern, text))]
        # The whole reply decides: one sentence alone is too short to be judged (a French one was taken for Dutch at 99 %, and
        # the reply already being spoken was cut). Child mode also looks at each sentence: a single language is allowed there.
        for sentence in re.findall(r".+?(?:[!?。！？;；]+|(?<!\d)\.(?!\d)|$)", text, flags=re.DOTALL) if mode == "Child" else ():
            contexts.extend([re.sub(japanese_pattern, " ", sentence),
                             "".join(re.findall(japanese_pattern, sentence))])
        seen = set()
        for context in contexts:
            for name in self.names:
                context = re.sub(re.escape(name), " ", context, flags=re.IGNORECASE)
            letters = " ".join(re.findall(r"[^\W\d_]+", context, flags=re.UNICODE))
            if letters in seen or not letters or letters.casefold() in self.terms:
                continue
            seen.add(letters)
            if mode == "Child" and not re.search(japanese_pattern, letters) and self.child_language in ("fr", "en"):
                # Short French/English spans: decided by word markers, toward the child language.
                own = CHILD_LANGUAGES[self.child_language]
                if self.latin_language(letters, own) != own:
                    return "en" if self.child_language == "fr" else "fr"
            minimum = self.config["short_detection_letters"] if mode == "Child" else self.config["min_detection_letters"]
            if sum(char.isalpha() for char in letters) < minimum:
                continue  # Ambiguous short text is assessed through its full context above.
            # Keep linguistic cues: apostrophes, hyphens and punctuation.
            # The letters-only form is for length/duplicate checks, not classification.
            language, confidence = self.detector.classify(context.strip())
            if language not in allowed and confidence >= self.config["min_rejection_confidence"]:
                logging.warning("Language filter: %s, confidence %.1f%%, passage checked=%r",
                                language, confidence * 100, excerpt(context.strip()))
                return language
        return None
