"""Memory browsing and audited manual changes; standard library only, no model at import."""

import sys as _identity_sys
from pathlib import Path as _IdentityPath
_identity_sys.path.insert(0, str(_IdentityPath(__file__).resolve().parent.parent / 'MainApp'))
from identity_settings import PRIMARY_MODE
from contextlib import closing
from pathlib import Path
import hashlib
import json
import sqlite3
import time
import uuid

NAMESPACES = ('local', 'gemini', 'gpt', 'shared')
CONTEXTS = (PRIMARY_MODE, 'Famille', 'Mio', 'Adult', 'Child')
PROPERTIES = ('other', 'preference', 'identity', 'operation', 'relationship', 'birth_date', 'name', 'hair_color', 'eye_color')
ACTIVE = ('active', 'legacy')

class MemoryConflict(ValueError):
    pass

def instance_id(memory_root):
    return hashlib.sha256(str(Path(memory_root).resolve()).casefold().encode()).hexdigest()

def db_path(memory_root, namespace):
    if namespace not in NAMESPACES:
        raise ValueError('Unknown memory.')
    name = {'local': 'souvenirs.sqlite3', 'gemini': 'souvenirs-gemini.sqlite3',
            'gpt': 'souvenirs-gpt.sqlite3', 'shared': 'echanges_mio_gemini.sqlite3'}[namespace]
    return Path(memory_root) / 'data' / name

def tables(db):
    return {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}

def read_connection(path):
    db = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    return db

def base_sql(db, namespace):
    known = tables(db)
    if namespace == 'shared':
        if 'exchanges' not in known:
            return None
        decisions = 'decisions' in known
        controls = 'exchange_controls' in known
        choice = 'd.text' if decisions else 'NULL'
        state = "COALESCE(c.state,'active')" if controls else "'active'"
        return ("SELECT e.id,'Mio + Gemini' AS context,COALESCE(" + choice + ",e.conclusion) AS fact,e.created AS created_at,"
                "CASE WHEN " + state + "<>'active' THEN " + state + " WHEN " + choice + " IS NOT NULL THEN 'active' ELSE 'review' END AS state,"
                "'' AS entity,'other' AS property,e.transcript AS source_text,e.id AS source_id,e.created AS source_time,"
                "e.topic AS topic,e.conclusion AS original_conclusion," + choice + " AS decision,"
                "'AI exchanges stay unverified; storing a decision is a manual approval.' AS reason "
                "FROM exchanges e " + ('LEFT JOIN decisions d ON d.exchange_id=e.id ' if decisions else '')
                + ('LEFT JOIN exchange_controls c ON c.exchange_id=e.id ' if controls else ''))
    if 'memories' not in known:
        return None
    if 'memory_details' in known:
        return ("SELECT m.id,m.context,m.fact,m.created_at,COALESCE(d.state,'review') AS state,"
                "COALESCE(d.entity,'') AS entity,COALESCE(d.property_name,'other') AS property,"
                "COALESCE(d.source_text,'') AS source_text,COALESCE(d.source_id,'') AS source_id,"
                "d.source_time AS source_time,COALESCE(d.reason,'Old source, to be checked.') AS reason "
                "FROM memories m LEFT JOIN memory_details d ON d.memory_id=m.id")
    return ("SELECT id,context,fact,created_at,'review' AS state,'' AS entity,'other' AS property,"
            "'' AS source_text,'' AS source_id,NULL AS source_time,'Old source, to be checked.' AS reason FROM memories")

def stamp(row):
    value = {k: row.get(k) for k in ('id', 'fact', 'context', 'state', 'entity', 'property', 'source_text', 'source_id', 'topic', 'decision', 'reason')}
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def detail_from(db, namespace, memory_id):
    sql = base_sql(db, namespace)
    if not sql:
        raise ValueError('This memory holds nothing yet.')
    row = db.execute('SELECT * FROM (' + sql + ') WHERE id=?', (memory_id,)).fetchone()
    if row is None:
        raise ValueError('This memory was not found in the selected list.')
    result = dict(row)
    result['version'] = stamp(result)
    if 'memory_manual_changes' in tables(db):
        changes = db.execute('SELECT action,changed_at,before_json FROM memory_manual_changes WHERE memory_id=? ORDER BY change_id DESC LIMIT 6', (str(memory_id),)).fetchall()
        result['changes'] = [{'action': c[0], 'date': c[1], 'previous_text': json.loads(c[2] or '{}').get('fact', '')} for c in changes]
    else:
        result['changes'] = []
    return result

def browse(memory_root, namespace, query='', state='all', offset=0, limit=30):
    path = db_path(memory_root, namespace)
    if state not in ('all', 'active', 'review', 'disabled', 'deleted'):
        raise ValueError('Unknown filter.')
    offset, limit = max(0, int(offset)), min(50, max(1, int(limit)))
    if not path.exists():
        return {'items': [], 'total': 0, 'counts': {}, 'offset': offset, 'limit': limit}
    with closing(read_connection(path)) as db:
        sql = base_sql(db, namespace)
        if not sql:
            return {'items': [], 'total': 0, 'counts': {}, 'offset': offset, 'limit': limit}
        counts = dict(db.execute('SELECT state,COUNT(*) FROM (' + sql + ') GROUP BY state').fetchall())
        clauses, args = [], []
        if state == 'active':
            clauses.append("state IN ('active','legacy')")
        elif state != 'all':
            clauses.append('state=?')
            args.append(state)
        if query.strip():
            escaped = query.strip()[:200].replace('!', '!!').replace('%', '!%').replace('_', '!_')
            clauses.append("(fact LIKE ? ESCAPE '!' OR entity LIKE ? ESCAPE '!')")
            args.extend(['%' + escaped + '%'] * 2)
        where = (' WHERE ' + ' AND '.join(clauses)) if clauses else ''
        total = db.execute('SELECT COUNT(*) FROM (' + sql + ')' + where, args).fetchone()[0]
        rows = db.execute('SELECT id,context,substr(fact,1,160) AS fact,created_at,state FROM (' + sql + ')' + where + ' ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?', [*args, limit, offset]).fetchall()
        return {'items': [dict(row) for row in rows], 'total': total, 'counts': counts, 'offset': offset, 'limit': limit}

def detail(memory_root, namespace, memory_id):
    path = db_path(memory_root, namespace)
    if not path.exists():
        raise ValueError('This memory is empty.')
    with closing(read_connection(path)) as db:
        return detail_from(db, namespace, memory_id)

def audit_schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS memory_manual_changes (change_id INTEGER PRIMARY KEY, memory_id TEXT NOT NULL, action TEXT NOT NULL, changed_at INTEGER NOT NULL, before_json TEXT NOT NULL, after_json TEXT NOT NULL)')
    db.execute('CREATE INDEX IF NOT EXISTS memory_manual_change_id ON memory_manual_changes(memory_id,change_id)')
    db.execute('CREATE TABLE IF NOT EXISTS memory_manual_blocks (context TEXT NOT NULL, normalized_fact TEXT NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(context,normalized_fact))')

def shared_schema(db):
    db.execute("CREATE TABLE IF NOT EXISTS exchange_controls (exchange_id TEXT PRIMARY KEY,state TEXT NOT NULL DEFAULT 'active')")

def audit(db, memory_id, action, before, after):
    def clean(value):
        return {k: v for k, v in value.items() if k not in ('changes', 'version')}
    db.execute('INSERT INTO memory_manual_changes(memory_id,action,changed_at,before_json,after_json) VALUES(?,?,?,?,?)',
               (str(memory_id), action, int(time.time()), json.dumps(clean(before), ensure_ascii=False), json.dumps(clean(after), ensure_ascii=False)))

def verify_version(current, payload):
    if not payload.get('version') or current['version'] != payload['version']:
        raise MemoryConflict('This memory changed since it was shown. Refresh the list before editing it.')

def restored_state(db, memory_id):
    row = db.execute("SELECT before_json FROM memory_manual_changes WHERE memory_id=? AND action='delete' ORDER BY change_id DESC LIMIT 1", (str(memory_id),)).fetchone()
    state = json.loads(row[0]).get('state') if row else 'disabled'
    return state if state in ('active', 'legacy', 'review', 'disabled', 'superseded') else 'disabled'

def mutate_vector(database, db_lock, embed, config, namespace, payload):
    if namespace not in ('local', 'gemini', 'gpt'):
        raise ValueError('Unknown memory list.')
    action = payload.get('action')
    if action not in ('create', 'update', 'delete', 'restore'):
        raise ValueError('Unknown action.')
    memory_id = payload.get('id')
    before = {}
    if action != 'create':
        if type(memory_id) is not int:
            raise ValueError('Invalid memory identifier.')
        with db_lock, closing(database(namespace)) as db:
            db.row_factory = sqlite3.Row
            before = detail_from(db, namespace, memory_id)
            verify_version(before, payload)
        if before['state'] == 'deleted' and action != 'restore':
            raise ValueError('Restore this memory before editing it.')
    vector = None
    if action in ('create', 'update'):
        fact = ' '.join(str(payload.get('fact', '')).split())
        context = payload.get('context', before.get('context', PRIMARY_MODE))
        if not 8 <= len(fact) <= int(config['max_fact_chars']):
            raise ValueError(('A memory must contain between 8 and ' + str(config['max_fact_chars']) + ' characters.'))
        if context not in CONTEXTS or type(payload.get('enabled', True)) is not bool:
            raise ValueError('Invalid category or switch.')
        entity = str(payload.get('entity', before.get('entity', ''))).strip()
        property_name = payload.get('property', before.get('property', 'other'))
        if len(entity) > 100 or property_name not in PROPERTIES:
            raise ValueError('Invalid person or type of information.')
        # Only a new or edited sentence uses the resident embedding model.
        if action == 'create' or fact != before['fact']:
            vector = embed(fact).tobytes()
    with db_lock, closing(database(namespace)) as db:
        db.row_factory = sqlite3.Row
        with db:
            db.execute('BEGIN IMMEDIATE')
            audit_schema(db)
            if action != 'create':
                current = detail_from(db, namespace, memory_id)
                verify_version(current, payload)
            if action == 'create':
                memory_id = db.execute('INSERT INTO memories(context,fact,normalized_fact,vector,created_at) VALUES(?,?,?,?,?)', (context, fact, fact.casefold(), vector, int(time.time()))).lastrowid
                db.execute('INSERT INTO memory_details(memory_id,entity,property_name,source_text,source_id,source_time,state,reason) VALUES(?,?,?,?,?,?,?,?)',
                           (memory_id, entity, property_name, fact, 'manual-' + uuid.uuid4().hex, int(time.time()), 'active' if payload.get('enabled', True) else 'disabled', 'Memory typed and approved by the user.'))
            elif action == 'update':
                if fact != before['fact'] or context != before['context']:
                    db.execute('INSERT OR REPLACE INTO memory_manual_blocks VALUES(?,?,?)', (before['context'], before['fact'].casefold(), 'Former text corrected by hand.'))
                db.execute('DELETE FROM memory_manual_blocks WHERE context=? AND normalized_fact=?',(context,fact.casefold()))
                db.execute('UPDATE memories SET fact=?,normalized_fact=?,context=? WHERE id=?', (fact, fact.casefold(), context, memory_id))
                if vector is not None:
                    db.execute('UPDATE memories SET vector=? WHERE id=?', (vector, memory_id))
                db.execute('UPDATE memory_details SET entity=?,property_name=? WHERE memory_id=?', (entity, property_name, memory_id))
                db.execute('UPDATE memory_details SET state=?,reason=?,superseded_by=NULL WHERE memory_id=?', ('active' if payload['enabled'] else 'disabled', 'Corrected by the user; original source kept.', memory_id))
            elif action == 'delete':
                db.execute("UPDATE memory_details SET state='deleted',reason='Reversible removal by the user.' WHERE memory_id=?", (memory_id,))
            else:
                if before['state'] != 'deleted':
                    raise ValueError('This memory is not deleted.')
                db.execute('UPDATE memory_details SET state=?,reason=? WHERE memory_id=?', (restored_state(db, memory_id), 'Restored by hand; previous state back.', memory_id))
            if action in ('create','update'):
                db.execute('CREATE TABLE IF NOT EXISTS memory_stt_quality (memory_id INTEGER PRIMARY KEY, score REAL, origin TEXT NOT NULL)')
                db.execute("INSERT OR REPLACE INTO memory_stt_quality VALUES(?,NULL,'manual')",(memory_id,))
            after = detail_from(db, namespace, memory_id)
            audit(db, memory_id, action, before, after)
        return {'namespace': namespace, 'item': detail_from(db, namespace, memory_id)}

def mutate_shared(memory_root, payload):
    path = db_path(memory_root, 'shared')
    if not path.exists():
        raise ValueError('There is no shared exchange to edit.')
    action = payload.get('action')
    if action not in ('update', 'delete', 'restore'):
        raise ValueError('Choose an existing exchange. Add a new memory in Mio, Gemini or GPT.')
    with closing(sqlite3.connect(path, timeout=2)) as db:
        db.row_factory = sqlite3.Row
        with db:
            db.execute('BEGIN IMMEDIATE')
            shared_schema(db)
            audit_schema(db)
            before = detail_from(db, 'shared', payload.get('id'))
            verify_version(before, payload)
            if before['state'] == 'deleted' and action != 'restore':
                raise ValueError('Restore this exchange before editing it.')
            if action == 'update':
                fact = str(payload.get('fact', '')).strip()
                if not 8 <= len(fact) <= 3500 or type(payload.get('enabled')) is not bool:
                    raise ValueError('The decision must contain between 8 and 3500 characters.')
                # Changing the retained decision does not rewrite either model's original words.
                if fact != before['fact'] or payload.get('confirm'):
                    db.execute('INSERT OR REPLACE INTO decisions VALUES(?,?,?,?)', (payload['id'], fact, time.time(), 'manual_memory_editor'))
                state = 'active' if payload['enabled'] else 'disabled'
            elif action == 'delete':
                state = 'deleted'
            else:
                if before['state'] != 'deleted':
                    raise ValueError('This exchange is not deleted.')
                state = restored_state(db, payload['id'])
                if state == 'review':
                    state = 'active'  # Without a human decision, the displayed state stays review.
            db.execute('INSERT OR REPLACE INTO exchange_controls VALUES(?,?)', (payload['id'], state))
            after = detail_from(db, 'shared', payload['id'])
            audit(db, payload['id'], action, before, after)
        return {'namespace': 'shared', 'item': detail_from(db, 'shared', payload['id'])}
