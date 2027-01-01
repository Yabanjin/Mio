"""Exact probabilities of emitted text tokens, without modifying CTranslate2."""
import math
import json
import logging
from pathlib import Path

import ctranslate2
import numpy as np
import torch


LANGUAGE = Path(__file__).resolve().parent.parent / 'settings/components/language.json'


def interface_language():
    try:
        return json.loads(LANGUAGE.read_text(encoding='utf-8-sig')).get('interface_language', 'en')
    except (OSError, ValueError):
        return 'en'


class TokenConfidenceDecoder:
    """language_fallback: language kept when no allowed one is heard clearly; "interface" follows the interface language."""
    def __init__(self, decoder, end_of_text_token, language_fallback=None, allowed_languages=('en', 'fr', 'ja')):
        self.decoder = decoder
        self.end_of_text_token = end_of_text_token
        self.language_fallback = language_fallback or {}
        self.allowed_languages = tuple(allowed_languages)
        self.reset()

    def __getattr__(self, name):
        return getattr(self.decoder, name)

    def detect_language(self, *args, **kwargs):
        results = self.decoder.detect_language(*args, **kwargs)
        policy = self.language_fallback
        if not policy.get('enabled', False):
            return results
        language = interface_language() if policy['language'] == 'interface' else policy['language']
        if language not in self.allowed_languages:
            language = self.allowed_languages[0]
        token = '<|' + language + '|>'
        others = {'<|' + code + '|>' for code in self.allowed_languages} - {token}
        adjusted = []
        for candidates in results:
            candidates = list(candidates)
            preferred = next((item for item in candidates if item[0] == token), None)
            alternatives = [item for item in candidates
                            if item[0] in others
                            and item[1] >= policy['alternative_minimum_probability']]
            selected = max(alternatives, key=lambda item: item[1]) if alternatives else preferred
            if candidates and selected and candidates[0][0] != selected[0]:
                leader, score = candidates[0]
                logging.info('Language before transcription: detected %s %.3f; kept %s %.3f; threshold of the other languages %.2f (scores unchanged).',
                             leader, score, selected[0], selected[1], policy['alternative_minimum_probability'])
                candidates.remove(selected)
                candidates.insert(0, selected)
            adjusted.append(candidates)
        return adjusted

    def reset(self):
        self.last_values = []
        self.tokens = []
        self.probabilities = []
        self.cursor = 0
        self.probability_sum = 0.0
        self.token_count = 0

    def generate(self, *args, **kwargs):
        if kwargs.get("beam_size", 1) != 1:
            raise ValueError("The Whisper probability calculation needs beam_size=1; set this field to 1")
        kwargs["return_logits_vocab"] = True
        results = self.decoder.generate(*args, **kwargs)
        if len(results) != 1:
            raise RuntimeError("The score calculation expects one sentence per decoding")
        result = results[0]
        tokens = result.sequences_ids[0]
        if not result.logits or len(result.logits[0]) < len(tokens):
            raise RuntimeError("Individual token distributions missing")
        steps = [(token, logits) for token, logits in zip(tokens, result.logits[0])
                 if token < self.end_of_text_token]
        self.tokens = [token for token, _ in steps]
        self.probabilities = []
        self.cursor = 0
        for offset in range(0, len(steps), 32):
            batch = steps[offset:offset + 32]
            if all(isinstance(v, ctranslate2.StorageView)
                   and v.device in ("cuda", ctranslate2.Device.cuda) for _, v in batch):
                with torch.inference_mode():
                    logits = torch.stack([torch.as_tensor(v, device="cuda").reshape(-1)
                                          for _, v in batch]).float()
                    ids = torch.tensor([token for token, _ in batch], device="cuda")
                    values = torch.exp(logits.gather(1, ids[:, None]).squeeze(1)
                                       - torch.logsumexp(logits, dim=1)).tolist()
            else:
                values = []
                for token, logits in batch:
                    if isinstance(logits, ctranslate2.StorageView):
                        logits = logits.to_device(ctranslate2.Device.cpu)
                    logits = np.asarray(logits, dtype=np.float64).reshape(-1)
                    weights = np.exp(logits - np.max(logits))
                    values.append(float(weights[token] / weights.sum()))
            if any(not math.isfinite(p) or not 0 <= p <= 1 for p in values):
                raise RuntimeError("Invalid score distribution")
            self.probabilities.extend(values)
        return results

    def accept(self, emitted_tokens):
        """Only count tokens actually yielded, not discarded/no-speech windows."""
        tokens = [token for token in emitted_tokens if token < self.end_of_text_token]
        self.last_values = []
        if not tokens:
            return 0.0
        for start in range(self.cursor, len(self.tokens) - len(tokens) + 1):
            if self.tokens[start:start + len(tokens)] == tokens:
                values = self.probabilities[start:start + len(tokens)]
                self.last_values = list(values)
                self.cursor = start + len(tokens)
                self.probability_sum += sum(values)
                self.token_count += len(tokens)
                return sum(values) / len(values)
        raise RuntimeError("The transcribed tokens do not match the decoder scores")

    def mean(self):
        return self.probability_sum / self.token_count if self.token_count else 0.0
