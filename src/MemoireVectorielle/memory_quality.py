"""Shared STT admission policy for memory; no model or background worker."""
import json
import math
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent


def threshold():
    from memory_settings_validation import validate_client
    value = json.loads((ROOT/'MainApp/config/memoire_vectorielle.json').read_text(encoding='utf-8-sig'))
    validate_client(value)
    return value['memory_min_stt_confidence']


def allowed(score, typed=False):
    return typed or (type(score) in (int,float) and math.isfinite(score) and score >= threshold())


def schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS memory_quality (key TEXT PRIMARY KEY, score REAL, origin TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS memory_links (key TEXT PRIMARY KEY, human_key TEXT NOT NULL)')
    db.execute('CREATE TABLE IF NOT EXISTS memory_quality_policy (id INTEGER PRIMARY KEY CHECK(id=1), threshold REAL NOT NULL)')
    db.execute('INSERT INTO memory_quality_policy VALUES(1,?) ON CONFLICT(id) DO UPDATE SET threshold=excluded.threshold WHERE threshold<>excluded.threshold',(threshold(),))
    definition = db.execute("SELECT sql FROM sqlite_master WHERE type='view' AND name='memory_messages'").fetchone()
    if definition is None or 'memory_quality' not in definition[0]:
        db.execute('DROP VIEW IF EXISTS memory_messages')
        db.execute("""CREATE VIEW memory_messages AS SELECT m.* FROM messages m
          LEFT JOIN memory_links l ON l.key=m.key
          LEFT JOIN memory_quality q ON q.key=CASE WHEN json_extract(m.speaker,'$.role')='user' THEN m.key
            ELSE COALESCE(l.human_key,replace(m.key,':reply-',':user-')) END
          WHERE (q.origin='typed' OR q.score >= (SELECT threshold FROM memory_quality_policy WHERE id=1))
          AND NOT EXISTS (SELECT 1 FROM excluded_messages x WHERE x.key=m.key OR x.key=q.key)""")


def record_score(db, key, score=None, typed=False):
    valid = type(score) in (int,float) and math.isfinite(score) and 0 <= score <= 1
    db.execute("""INSERT INTO memory_quality VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET
       score=COALESCE(excluded.score,memory_quality.score),
       origin=CASE WHEN excluded.origin='typed' THEN 'typed' ELSE memory_quality.origin END""",
       (key,score if valid else None,'typed' if typed else 'stt'))
