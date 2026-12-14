"""One fixed local profile, shared by its editor and runtime consumer."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent
FILES=('identite_mio.json','famille_connue.json')


def render(overrides=None, *, identity=None):
    overrides=overrides or {}
    result='Profile of Mio; active mode rules take priority:'
    for name in FILES:
        data=overrides.get(name)
        if data is None:
            data=json.loads((ROOT/'MemoireVectorielle'/name).read_text(encoding='utf-8-sig'))
        for fact in data.get('facts',[]):
            if isinstance(fact,str) and fact.strip():
                result+='\n- '+fact.strip()
    from identity_settings import render_persona
    return render_persona(result, identity)


def check(overrides=None):
    from context_budget import estimate
    from reranker_config import load
    text=render(overrides)
    maximum=load()['profile_tokens']
    if estimate(text)>maximum:
        raise ValueError('Local identity and family profile: approximately '+str(estimate(text))+' / '+str(maximum)+' tokens. Shorten the profile before saving.')
    return text
