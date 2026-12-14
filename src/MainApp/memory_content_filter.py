"""Exclude program notices from memory while preserving their chat display."""
import json
from pathlib import Path
from functools import lru_cache

@lru_cache(maxsize=1)
def automatic_replies():
    texts=set()
    for path in (Path(__file__).resolve().parent/'reponse_auto').glob('*/*.json'):
        try:value=json.loads(path.read_text(encoding='utf-8-sig'))
        except (OSError,ValueError):continue
        if isinstance(value,dict) and isinstance(value.get('text'),str):texts.add(value['text'].strip())
    return texts

def automatic_message(key, text, names=(), mio=True):
    if not mio:return False
    key=key.split(':',1)[-1]
    return (key.startswith(('auto-','switch-','budget-','no-model-','context-limit-','memory-pending-','liaison-reference-'))
            or any(str(name).casefold()=='interface' for name in names)
            or text.strip() in automatic_replies()
            or text.lstrip().startswith(('Action non effectuée :','Action effectuée.','Recherche du journal lancée en arrière-plan','Changement d’avatar demandé.','Outfit change requested.','Action not done:','Action done.','No model loaded')))
