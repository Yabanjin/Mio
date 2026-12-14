"""Local-only prompt counters: no network calls and no credential logging."""

import sys as _identity_sys
from pathlib import Path as _IdentityPath
_identity_sys.path.insert(0, str(_IdentityPath(__file__).resolve().parent.parent / 'MainApp'))
from identity_settings import PRIMARY_MODE, render_persona
from pathlib import Path
import json
from context_budget import ROOT, estimate, local_profile

# Fixed field capacities. Never borrow unused space from another prompt.
# Per-field ceilings; combined prompts also obey context_allocations.json.
# Prompt file names: English in Mio Chat App, French in older installations; the existing one is used.
PROMPT_NAMES = {'Common': ('Common', 'Common'), 'Child': ('Child', 'Child'), 'Adult': ('Adult', 'Adult')}


def prompt_file(role):
    """Name (without .txt) of the prompt file for a role: Common, Child or Adult."""
    for name in PROMPT_NAMES[role]:
        if (ROOT / 'MainApp/prompt' / (name + '.txt')).is_file():
            return name
    return PROMPT_NAMES[role][0]


PROMPT_LIMITS = {prompt_file('Common'): 300, PRIMARY_MODE: 2000, prompt_file('Adult'): 500, prompt_file('Child'): 500}
ONLINE_PROMPT_LIMIT = 20480


def counter(path, value):
    path = Path(path)
    if path == ROOT / 'MemoireVectorielle/Memoire long therme/settings.json':
        from compaction_context import validate_instruction_budget
        from evolving_journal import RECOMPACTION_PROMPT
        used, maximum = validate_instruction_budget(value, RECOMPACTION_PROMPT.format(target=min(1500, value['summary_tokens']), limit=value['summary_tokens']))
        return used, maximum, 'Summary instructions: longest variant, tags and retry included. Dedicated margin of 500 tokens; sources, previous summary and output are reserved separately.'
    if path.parent == ROOT / 'MainApp/prompt' and path.stem in PROMPT_LIMITS:
        return estimate(render_persona(str(value).strip())), PROMPT_LIMITS[path.stem], 'Plafond fixe de ce prompt.'
    if path.parent == ROOT / 'settings/online' and path.stem in ('gpt','gemini'):
        maximum = ONLINE_PROMPT_LIMIT
        return estimate(value.get('provider_instruction', '')), maximum, 'Estimate of the personality text only. History, memory, avatars and reply have their own fixed reserves.'
    return None

def validate_language_fields(value):
    # Child mode reply language (Settings > Personality > When a child is present).
    if 'child_reply_language' in value and value['child_reply_language'] not in ('fr', 'en', 'ja'):
        raise ValueError('child_reply_language: fr, en or ja.')
    for languages in value.get('mode_languages', {}).values():
        if not languages or not set(languages) <= {'fr', 'en', 'ja'}:
            raise ValueError('Reply language: tick at least one language.')
    limits = local_profile()['internal_instruction_fields']
    for key, maximum in limits.items():
        if key in value and estimate(value[key]) > maximum:
            raise ValueError(f'{key}: approximately {estimate(value[key])} / {maximum} tokens. Shorten this field before saving.')
