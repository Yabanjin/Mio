"""Semantic journal recall through the existing embedding service; no model at import."""
import hashlib
from contextlib import closing
import json
import logging
import re
import sqlite3
import struct
from pathlib import Path


# Only the latest query vector is kept (a few KB): one search sends ~60 batches with the same query.
_LAST_QUERY = (None, None)


def rank_cached(payload, embed, config, cache_path):
    global _LAST_QUERY
    query, texts = payload.get('query'), payload.get('texts')
    if not isinstance(query, str) or not query.strip() or len(query) > 1800:
        raise ValueError('Journal query must contain 1 to 1800 characters.')
    if not isinstance(texts, list) or not 1 <= len(texts) <= 32 or any(
            not isinstance(t, str) or not t.strip() or len(t) > 700 for t in texts):
        raise ValueError('Journal search accepts 1 to 32 passages of at most 700 characters.')
    query_key = (config['model'], query)
    last_key, last_vector = _LAST_QUERY
    if last_key == query_key:
        query_vector = last_vector
    else:
        query_vector = list(embed(query))
        _LAST_QUERY = (query_key, query_vector)
    scores = []
    with closing(sqlite3.connect(cache_path, timeout=3)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector BLOB NOT NULL)')
        for text in texts:
            key = vector_key(config['model'], text)
            row = db.execute('SELECT vector FROM embeddings WHERE key=?', (key,)).fetchone()
            if row:
                vector = struct.unpack('<'+'f'*(len(row[0])//4), row[0])
            else:
                vector = list(embed(text))
                db.execute('INSERT OR IGNORE INTO embeddings VALUES (?,?)',
                           (key, struct.pack('<'+'f'*len(vector), *vector)))
            if len(vector) != len(query_vector):
                raise ValueError('Journal embedding dimensions differ.')
            scores.append(float(sum(a*b for a,b in zip(query_vector, vector))))
    return dict(scores=scores, min_similarity=config['min_similarity'])


NEW_AT_ONCE = 32  # vectors computed during a question, about half a second; the others wait for Mio's sleep


def vector_key(model, text):
    return hashlib.sha256((model+'\n'+text).encode()).hexdigest()


def without_waiting(passages, root):
    """The passages whose vector is ready, plus the newest of the others: a question never waits for thousands of
    vectors (first start, new format). The search by words still covers every passage."""
    cache = root/'MemoireVectorielle/data/journal_embeddings.sqlite3'
    model = json.loads((root/'MemoireVectorielle/config.json').read_text(encoding='utf-8-sig'))['model']
    known = set()
    if cache.is_file():
        with closing(sqlite3.connect(cache, timeout=3)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector BLOB NOT NULL)')
            known = {key for key, in db.execute('SELECT key FROM embeddings')}
    ready, missing = [], []
    for item in passages:
        (ready if vector_key(model, item.get('stable') or item['text']) in known else missing).append(item)
    if len(missing) <= NEW_AT_ONCE:
        return passages
    logging.info('Memory: %s passages not prepared yet, left for Mio’s sleep; searched by words only.', len(missing)-NEW_AT_ONCE)
    return ready + sorted(missing, key=lambda item: item.get('day', ''), reverse=True)[:NEW_AT_ONCE]


def prepare(texts, proceed):
    """Compute in advance the vectors missing from the cache. False when interrupted (Mio woke up)."""
    from http_sessions import http_session
    from memory_management import instance_id
    root = Path(__file__).resolve().parent.parent
    config = json.loads((root/'MainApp/config/memoire_vectorielle.json').read_text(encoding='utf-8-sig'))
    model = json.loads((root/'MemoireVectorielle/config.json').read_text(encoding='utf-8-sig'))['model']
    wanted = {vector_key(model, text): text for text in texts}
    cache = root/'MemoireVectorielle/data/journal_embeddings.sqlite3'
    known = set()
    if cache.is_file():
        with closing(sqlite3.connect(cache, timeout=3)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS embeddings (key TEXT PRIMARY KEY, vector BLOB NOT NULL)')
            known = {key for key, in db.execute('SELECT key FROM embeddings')}
            stale = known - wanted.keys()
            if len(stale) > len(wanted):  # texts that no longer exist: the cache never grows without limit
                db.executemany('DELETE FROM embeddings WHERE key=?', ((key,) for key in stale))
    missing = [text for key, text in wanted.items() if key not in known]
    for start in range(0, len(missing), 32):
        if not proceed():
            return False
        with http_session().post(config['url'].rstrip('/')+'/journal-rank', json=dict(
                memory_instance=instance_id(root/'MemoireVectorielle'), query='memory',
                texts=missing[start:start+32]), timeout=30) as response:
            response.raise_for_status()
    if missing:
        logging.info('Memory prepared while Mio sleeps: %s new passages of %s.', len(missing), len(wanted))
    return True


def shortlist(passages, query, maximum):
    """Standard vector candidate retrieval; final relevance belongs to the reranker."""
    from http_sessions import http_session
    from memory_management import instance_id
    root=Path(__file__).resolve().parent.parent
    config=json.loads((root/'MainApp/config/memoire_vectorielle.json').read_text(encoding='utf-8-sig'))
    scores=[]
    try:
        passages=without_waiting(passages,root)
        for start in range(0,len(passages),32):
            batch=passages[start:start+32]
            with http_session().post(config['url'].rstrip('/')+'/journal-rank',json=dict(
                    memory_instance=instance_id(root/'MemoireVectorielle'),query=query[:1800],
                    texts=[item.get('stable') or item['text'] for item in batch]),timeout=float(config['search_timeout_seconds'])) as response:
                response.raise_for_status();result=response.json()
            if len(result['scores'])!=len(batch):raise ValueError('Incomplete vector candidate scores.')
            scores.extend(result['scores'])
    except Exception:
        logging.warning('Vector candidate lookup unavailable; no vector candidates returned.')
        return []
    return [item for _,item in sorted(zip(scores,passages),key=lambda pair:pair[0],reverse=True)[:maximum]]


def hybrid_shortlist(passages, query, maximum):
    """Half vector, half lexical candidates; the learned reranker makes the final choice."""
    import math
    import unicodedata
    from collections import Counter
    def terms(text):
        text = ''.join(c for c in unicodedata.normalize('NFKD', text.casefold())
                       if not unicodedata.combining(c))
        return re.findall(r'[^\W_]+', text, flags=re.UNICODE)
    def key(item):
        return ' '.join(item['text'].casefold().split())
    if maximum <= 0 or not passages:
        return []
    vector_limit = maximum // 2
    lexical_limit = maximum - vector_limit
    vectors = shortlist(passages, query, vector_limit)[:vector_limit] if vector_limit else []
    # Metadata (date/speaker) is not evidence that the passage matches the question.
    documents = [Counter(terms(item['text'].partition(': ')[2] or item['text'])) for item in passages]
    query_terms = set(terms(query))
    frequencies = Counter(term for doc in documents for term in query_terms if term in doc)
    average = sum(sum(doc.values()) for doc in documents) / len(documents) or 1
    scored = []
    for index, doc in enumerate(documents):
        length = sum(doc.values())
        score = 0.0
        for term in query_terms:
            count = doc[term]
            if count:
                idf = math.log(1 + (len(documents) - frequencies[term] + 0.5) / (frequencies[term] + 0.5))
                score += idf * count * 2.2 / (count + 1.2 * (0.25 + 0.75 * length / average))
        if score > 0:
            scored.append((score, index))
    result = []
    seen = set()
    for item in vectors:
        if key(item) not in seen:
            result.append(item); seen.add(key(item))
    vector_count = len(result)
    lexical_count = 0
    for score, index in sorted(scored, key=lambda pair: (-pair[0], pair[1])):
        item = passages[index]
        if key(item) in seen:
            continue
        result.append(item); seen.add(key(item)); lexical_count += 1
        if lexical_count >= lexical_limit:
            break
    logging.info('Hybrid memory candidates: vector=%s lexical=%s total=%s cap=%s.',
                 vector_count, lexical_count, len(result), maximum)
    return result
