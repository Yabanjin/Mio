"""Versioned journal: chronological consolidation with later human corrections.

Raw archives and the shared STT/Stop admission policy remain authoritative.
No model-generated source IDs are required or stored in the recalled prose.
"""
import hashlib
import json
import logging
import re
import time
from datetime import date, datetime, timedelta

_retry_at = 0.0
_failures = {}
_rate_streak = 0  # consecutive online quota refusals (429): waits double, never suspend a level
_suspended = {}


# Pyramid v2: week/month/year are evolving memories consolidated by repetition, one child merged per pass.
PYRAMID_VERSION = 2
UPPER_KEYS = ('week_prompt', 'month_prompt', 'year_prompt', 'week_tokens', 'month_tokens', 'year_tokens')
# Recall-only settings: they never change what a daily memory contains.
RECALL_KEYS = ('period_recall_enabled', 'period_timeout_seconds')


def signature(settings, tier='daily'):
    """One policy per level: changing the weekly prompt or size never invalidates daily memories."""
    if tier == 'daily':
        value = {k: v for k, v in settings.items() if k not in UPPER_KEYS and k not in RECALL_KEYS}
    else:
        value = {'pyramid': PYRAMID_VERSION, 'prompt': settings[tier+'_prompt'], 'tokens': settings[tier+'_tokens']}
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def schema(db):
    db.execute('CREATE TABLE IF NOT EXISTS evolving_journal (id INTEGER PRIMARY KEY, tier TEXT NOT NULL, period TEXT NOT NULL, day TEXT NOT NULL, cursor INTEGER NOT NULL, offset INTEGER NOT NULL, review_cursor INTEGER NOT NULL, review_offset INTEGER NOT NULL, summary TEXT NOT NULL, policy TEXT NOT NULL, created TEXT NOT NULL)')
    db.execute('CREATE INDEX IF NOT EXISTS evolving_journal_latest ON evolving_journal(tier,period,id)')
    db.execute('CREATE TABLE IF NOT EXISTS evolving_journal_sources (snapshot INTEGER NOT NULL, message INTEGER NOT NULL, PRIMARY KEY(snapshot,message))')
    # Raw messages removed by the monthly purge after their month was condensed: not a Stop, summaries stay valid.
    db.execute('CREATE TABLE IF NOT EXISTS purged_messages (id INTEGER PRIMARY KEY, month TEXT NOT NULL)')
    # A child (day/week/month) merged into its parent memory: never compacted again, and may be deleted.
    db.execute('CREATE TABLE IF NOT EXISTS journal_absorbed (child_tier TEXT NOT NULL, child_period TEXT NOT NULL, parent_tier TEXT NOT NULL, parent_period TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(child_tier,child_period))')


def latest(db, tier, period, settings):
    row = db.execute('SELECT id,day,cursor,offset,review_cursor,review_offset,summary,policy,created FROM evolving_journal WHERE tier=? AND period=? ORDER BY id DESC LIMIT 1', (tier,period)).fetchone()
    if not row:
        return None
    # Week/month/year: their children are absorbed (and may be deleted), so they could never be rebuilt.
    # A new prompt or size applies to the next merges; it never invalidates an existing level memory.
    if tier != 'daily':
        pass
    elif row[7] != signature(settings, tier):
        # Explicit one-time prompt transition: retain completed source cursors.
        from long_term_memory import ROOT
        try:
            compatible = json.loads((ROOT/'logs/memory-compaction-compatible-policies.json').read_text(encoding='utf-8-sig'))
        except (OSError, ValueError):
            compatible = {}
        if row[7] not in compatible.get(signature(settings, tier), []):
            return None
    # A Stop or a changed admission threshold invalidates derived state as well.
    if db.execute('SELECT 1 FROM evolving_journal_sources s LEFT JOIN memory_messages m ON m.id=s.message WHERE s.snapshot=? AND m.id IS NULL AND s.message NOT IN (SELECT id FROM purged_messages) LIMIT 1', (row[0],)).fetchone():
        return None
    return dict(zip(('id','day','cursor','offset','review_cursor','review_offset','summary','policy','created'),row))


def cutoff(tier, settings, today=None):
    today = today or date.today()
    if tier == 'week':
        return (today-timedelta(days=settings['recent_days']+settings['extra_detail_days']-1)).isoformat()
    if tier == 'month':
        return (today-timedelta(days=settings['monthly_after_days']-1)).isoformat()
    serial = today.year*12+today.month-1-settings['annual_after_months']+1
    return date(serial//12,serial%12+1,1).isoformat()


def raw_rows(db, where='1', args=()):
    return [dict(id=r[0],day=r[1],time=r[2],speaker=json.loads(r[3]),text=r[4])
            for r in db.execute('SELECT id,day,time,speaker,text FROM memory_messages WHERE '+where+' ORDER BY id', args)]


def pending(db, settings, heavy=True):
    schema(db)
    policy = signature(settings, 'daily')
    if _suspended.get('daily') != policy:
        absorbed_days = {p for (p,) in db.execute("SELECT child_period FROM journal_absorbed WHERE child_tier='daily'")}
        for (day,) in db.execute('SELECT DISTINCT day FROM memory_messages ORDER BY day'):
            if day in absorbed_days:
                continue  # Already merged into its week: its raw messages stay until the purge, never recompacted.
            state = latest(db,'daily',day,settings)
            cursor,offset = (state['cursor'],state['offset']) if state else (0,0)
            rows = raw_rows(db,'day=? AND (id>? OR (id=? AND ? > 0))',(day,cursor,cursor,offset))
            if rows:
                if day == date.today().isoformat():
                    from context_budget import estimate, prompt_allocation
                    from long_term_memory import ROOT
                    from compaction_context import instruction
                    engine=json.loads((ROOT/'settings/components/llm.json').read_text(encoding='utf-8-sig'))
                    safety=prompt_allocation('local',engine['model'])['reserves']['template_and_safety_margin']
                    base=estimate(instruction(settings))+estimate(state['summary'] if state else '')
                    room=max(0,engine['context_length']-settings['summary_tokens']-safety-base)*settings['daily_context_ratio']
                    size=estimate(json.dumps(rows,ensure_ascii=False))-estimate(rows[0]['text'][:offset])
                    if size < room*settings['daily_fill_ratio']:
                        continue
                return dict(tier='daily',period=day,day=day,rows=rows,offset=offset,state=state,review=False)
    # Pyramid: days -> calendar weeks -> calendar months -> year. Each level is an evolving memory:
    # one not-yet-absorbed child is merged per pass into the memory already written for the period
    # (consolidation by repetition), never the raw chat again.
    today=date.today()
    for tier in ('week','month','year'):
        if not heavy or _suspended.get(tier) == signature(settings, tier):
            continue
        for period, children, ready in upper_periods(db, tier, settings, today):
            if not ready or not children:
                continue
            state=latest(db,tier,period,settings)
            if tier=='year' and state and not state['offset']:
                # A yearly batch starts every N finished months (or at the end of the year), then runs to its end.
                year_over=date(int(period),12,31)<today
                if len(children)<settings['annual_after_months'] and not year_over:
                    continue
            child_period,child=children[0]
            return dict(tier=tier,period=period,day=child_period,offset=0,state=state,review=False,
                        rows=[dict(id=1,day=child_period,level=CHILD_TIER[tier],text=child['summary'])],
                        snapshots={1:child['id']},child=(CHILD_TIER[tier],child_period),remaining=len(children)-1)
    return None


CHILD_TIER={'week':'daily','month':'week','year':'month'}


def clip_part(text):
    """Keep a bounded part up to its last complete sentence."""
    text=text.strip()
    cut=max(text.rfind(mark) for mark in '.!?。！？')
    return text[:cut+1] if cut>len(text)//2 else text


def prepare_part(job, settings, engine, count):
    """Upper level: the memory already written for the period + ONE more lower-level memory, rewritten
    together so that what comes back is strengthened and one-off details fade (length imposed by the program)."""
    from context_budget import prompt_allocation
    from compaction_context import instruction, source_content
    row=job['rows'][0]
    previous=rememberable(job['state']['summary']) if job['state'] else ''
    conversation=[{'day':row['day'],'level':row['level'],'text':rememberable(row['text'],command_keywords())}]
    messages=[{'role':'system','content':instruction(settings,job['tier'])},
              {'role':'user','content':source_content(previous,conversation,job['tier'],False)}]
    stats=count(dict(url=engine['url'],model=engine['model'],messages=messages))
    limit=min(engine['context_length'],stats['context'])
    safety=prompt_allocation('local',engine['model'])['reserves']['template_and_safety_margin']
    cap=settings[job['tier']+'_tokens']
    if stats['tokens']+cap+safety>limit:
        raise ValueError('Source memory too long for the context; sources kept.')
    # cursor = number of children merged; offset = children left in a yearly batch (0 for weeks and months).
    merged=(job['state']['cursor'] if job['state'] else 0)+1
    return dict(messages=messages,ids=[row['id']],cursor=merged,offset=job.get('remaining',0) if job['tier']=='year' else 0,
                stats=dict(input_tokens=stats['tokens'],output_tokens=cap,context_tokens=limit,safety_tokens=safety))


def week_start(day):
    return day-timedelta(days=day.weekday())


def day_complete(db, day, settings):
    """A past day is complete when every admitted message is inside its daily summary."""
    state=latest(db,'daily',day,settings)
    if not state:
        return False,None
    left=db.execute('SELECT 1 FROM memory_messages WHERE day=? AND (id>? OR (id=? AND ?>0)) LIMIT 1',
                    (day,state['cursor'],state['cursor'],state['offset'])).fetchone()
    return (not left),state


def absorbed_into(db, tier, period):
    row=db.execute('SELECT parent_period FROM journal_absorbed WHERE child_tier=? AND child_period=?',(tier,period)).fetchone()
    return row[0] if row else None


def _known_days(db):
    return ({d for (d,) in db.execute('SELECT DISTINCT day FROM memory_messages')}
            | {d for (d,) in db.execute("SELECT DISTINCT period FROM evolving_journal WHERE tier='daily'")}
            | {d for (d,) in db.execute("SELECT child_period FROM journal_absorbed WHERE child_tier='daily'")})


def _known_weeks(db, days):
    return ({week_start(date.fromisoformat(d)).isoformat() for d in days}
            | {p for (p,) in db.execute("SELECT DISTINCT period FROM evolving_journal WHERE tier='week'")}
            | {p for (p,) in db.execute("SELECT child_period FROM journal_absorbed WHERE child_tier='week'")})


def _known_months(db, days):
    return ({d[:7] for d in days}
            | {p for (p,) in db.execute("SELECT DISTINCT period FROM evolving_journal WHERE tier='month'")}
            | {p for (p,) in db.execute("SELECT child_period FROM journal_absorbed WHERE child_tier='month'")})


def _month_over(month, today):
    year,number=map(int,month.split('-'))
    return date(year+number//12,number%12+1,1)<=today


def week_done(db, week, settings, today, days=None):
    """A week is finished when it is over, has a valid memory and every one of its days is absorbed in it."""
    start=date.fromisoformat(week)
    if start+timedelta(days=6)>=today or not latest(db,'week',week,settings):
        return False
    days=_known_days(db) if days is None else days
    inside=[d for d in ((start+timedelta(days=i)).isoformat() for i in range(7)) if d in days]
    return all(absorbed_into(db,'daily',d)==week for d in inside)


def month_done(db, month, settings, today, days=None):
    """A month is finished when it is over, has a valid memory and every week of it is absorbed in it."""
    if not _month_over(month, today) or not latest(db,'month',month,settings):
        return False
    days=_known_days(db) if days is None else days
    return all(absorbed_into(db,'week',w)==month for w in _known_weeks(db,days) if w[:7]==month)


def upper_periods(db, tier, settings, today):
    """Yield (period, [(child_period, child_state)] not yet absorbed, ready) oldest first for one level."""
    days=_known_days(db)
    if not days:
        return
    purged={m for (m,) in db.execute('SELECT DISTINCT month FROM purged_messages')}
    if tier=='week':
        for start in sorted({week_start(date.fromisoformat(d)) for d in days}):
            if start+timedelta(days=6)>=today or start.strftime('%Y-%m') in purged:
                continue  # Unfinished week, or week already absorbed by a purged (condensed) month.
            children=[];ready=True
            for d in ((start+timedelta(days=i)).isoformat() for i in range(7)):
                if d not in days or absorbed_into(db,'daily',d):
                    continue
                done,state=day_complete(db,d,settings)
                if not done:
                    ready=False;break
                children.append((d,state))
            yield start.isoformat(),children,ready
    elif tier=='month':
        weeks=_known_weeks(db,days)
        for month in sorted(_known_months(db,days)):
            if not _month_over(month,today) or month in purged:
                continue
            # A week belongs to the month of its Monday.
            children=[];ready=True
            for week in sorted(w for w in weeks if w[:7]==month):
                if absorbed_into(db,'week',week):
                    continue
                if not week_done(db,week,settings,today,days):
                    ready=False;break
                children.append((week,latest(db,'week',week,settings)))
            yield month,children,ready
    else:
        months=_known_months(db,days)
        for year in sorted({m[:4] for m in months}):
            children=[]
            for month in sorted(m for m in months if m[:4]==year):
                if absorbed_into(db,'month',month):
                    continue
                if month_done(db,month,settings,today,days):
                    children.append((month,latest(db,'month',month,settings)))
                else:
                    break
            yield year,children,True


def month_condensed(db, month, settings, today):
    return month_done(db, month, settings, today)


def purge_months(db, settings, keep_months, today):
    """Delete raw chat months older than the kept months, only once they are no longer needed:
    the month has a finished monthly summary, or none of its messages is used by memory.
    The day and week summaries of a condensed month are removed too; month and year summaries stay."""
    schema(db)
    serial=today.year*12+today.month-1-(keep_months-1)
    first_kept=date(serial//12,serial%12+1,1).strftime('%Y-%m')
    done=[]
    for (month,) in list(db.execute('SELECT DISTINCT substr(day,1,7) FROM messages WHERE substr(day,1,7)<? ORDER BY 1',(first_kept,))):
        admitted=db.execute('SELECT COUNT(*) FROM memory_messages WHERE substr(day,1,7)=?',(month,)).fetchone()[0]
        condensed=month_condensed(db,month,settings,today)
        # No summary can come when the journal is off (by the user, or an online engine without memory):
        # the month is then erased anyway once older than the kept months, so the archive never grows forever.
        if admitted and not condensed and settings.get('enabled'):
            logging.info('Chat cleanup: %s kept, its monthly memory is not finished.',month)
            continue
        rows=db.execute('SELECT id,key FROM messages WHERE substr(day,1,7)=?',(month,)).fetchall()
        db.executemany('INSERT OR IGNORE INTO purged_messages VALUES(?,?)',[(i,month) for i,_ in rows])
        lower=[]
        if condensed:
            lower=[r[0] for r in db.execute("SELECT id FROM evolving_journal WHERE tier IN ('daily','week') AND substr(period,1,7)=?",(month,))]
            db.executemany('DELETE FROM evolving_journal_sources WHERE snapshot=?',[(i,) for i in lower])
            db.executemany('DELETE FROM evolving_journal WHERE id=?',[(i,) for i in lower])
        keys=[(k,) for _,k in rows]
        for table,column in (('message_images','key'),('memory_quality','key'),('memory_links','key'),
                             ('excluded_messages','key'),('journal_seen','key'),('journal_evidence','message_key')):
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
                db.executemany(f'DELETE FROM {table} WHERE {column}=?',keys)
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily_block_sources'").fetchone():
            db.executemany('DELETE FROM daily_block_sources WHERE message_id=?',[(i,) for i,_ in rows])
        db.execute('DELETE FROM messages WHERE substr(day,1,7)=?',(month,))
        logging.info('Chat cleanup: %s erased (%s messages, %s absorbed day/week memories removed).',month,len(rows),len(lower))
        done.append((month,len(rows),len(lower)))
    purge_compacted(db, settings, today)
    return done


def _months_back(today, months):
    serial=today.year*12+today.month-1-months
    return date(serial//12,serial%12+1,min(today.day,28))


def purge_compacted(db, settings, today):
    """Rolling disk cleanup of summaries, ONLY for what is already absorbed in the level above:
    days as soon as their week holds them; weeks older than « week_summaries_kept_months » once their month
    holds them; months older than « month_summaries_kept_months » once the year holds them; years stay.
    An absorbed child is never compacted again (journal_absorbed), so deleting it cannot cause a loop.
    Windows in logging.json, outside the summary signatures."""
    from log_policy import settings as log_settings
    schema(db)
    keep=log_settings()
    plan=(('daily',None),
          ('week',_months_back(today,keep['week_summaries_kept_months']).isoformat()),
          ('month',_months_back(today,keep['month_summaries_kept_months']).strftime('%Y-%m')))
    for tier,cutoff in plan:
        removed=[]
        for (period,) in db.execute('SELECT child_period FROM journal_absorbed WHERE child_tier=? ORDER BY child_period',(tier,)).fetchall():
            if cutoff is not None and period>=cutoff:
                continue
            ids=[r[0] for r in db.execute('SELECT id FROM evolving_journal WHERE tier=? AND period=?',(tier,period))]
            if not ids:
                continue
            db.executemany('DELETE FROM evolving_journal_sources WHERE snapshot=?',[(i,) for i in ids])
            db.executemany('DELETE FROM evolving_journal WHERE id=?',[(i,) for i in ids])
            removed.append(period)
        if removed:
            logging.info('Cleanup of absorbed %s memories: %s.',tier,', '.join(removed))


def purge_invalid(db, today):
    """Keep only valid text: delete past-day messages that memory never uses (automatic notices,
    stopped exchanges, missing or too low STT score). Today's messages may still be in progress."""
    schema(db)
    rows=db.execute('SELECT id,key FROM messages WHERE day<? AND id NOT IN (SELECT id FROM memory_messages)',(today.isoformat(),)).fetchall()
    if not rows:
        return 0
    keys=[(k,) for _,k in rows]
    for table,column in (('message_images','key'),('memory_quality','key'),('memory_links','key'),
                         ('journal_seen','key'),('journal_evidence','message_key')):
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone():
            db.executemany(f'DELETE FROM {table} WHERE {column}=?',keys)
    # Stop markers (keys only) stay; automatic markers of erased messages are useless.
    db.executemany("DELETE FROM excluded_messages WHERE key=? AND reason<>'stopped'",keys)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='daily_block_sources'").fetchone():
        db.executemany('DELETE FROM daily_block_sources WHERE message_id=?',[(i,) for i,_ in rows])
    db.executemany('DELETE FROM messages WHERE id=?',[(i,) for i,_ in rows])
    logging.info('Archive cleanup: %s invalid messages erased (past days).',len(rows))
    return len(rows)


def purge_chat(today=None):
    """Archive cleanup: invalid text, then the monthly purge using “Conversations kept (months)” (logging.json)."""
    from long_term_memory import database, config, memory_switch_on
    from log_policy import settings as log_settings
    keep=log_settings()['chat_retention_months']
    today=today or date.today()
    with database() as db:
        invalid=purge_invalid(db,today)
        # Memory switched off: nothing is erased, the unfinished summaries wait for it to be turned on again.
        return dict(invalid=invalid,months=purge_months(db,config(),keep,today) if memory_switch_on() else [])


def command_keywords():
    # Transient lookup only. Neither this catalogue nor its IDs enter the journal.
    try:
        from avatar_discovery import avatar_data
        config=json.loads((avatar_data()/'settings.json').read_text(encoding='utf-8-sig'))
        return {p['keywords'].strip() for p in config.get('poseLibrary',[])+config.get('autoMixes',[])
                if isinstance(p.get('keywords'),str) and p['keywords'].strip()}
    except (ImportError,OSError,ValueError,KeyError):
        return set()


def rememberable(text, keywords=None):
    """Remove transient trigger syntax, preserving names and conversation prose."""
    text=re.sub(r'\[\[avatar:[^\]\r\n]*\]\]','(outfit change)',str(text),flags=re.I)
    text=re.sub(r'(?im)^\s*(?:ID\s*)?\d+\s*[—–:]\s*(.+)$',r'\1',text)
    text=re.sub(r'\bid\s*:?\s*(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|un|une|deux|trois|quatre|cinq|sept|huit|neuf|dix|[一二三四五六七八九十])\b','(temporary outfit reference)',text,flags=re.I)
    # Internal citation lists from old summaries are not part of a remembered fact.
    text=re.sub(r'\[(?:\s*\d+\s*[,;]?\s*)+\]','',text)
    text=re.sub(r'(?im)^.*?Mon avatar affiche la pose[^\n]*\n?', '', text)
    for keyword in sorted(keywords if keywords is not None else command_keywords(),key=len,reverse=True):
        text=re.sub(r'(?im)^\s*[-*•]?\s*'+re.escape(keyword)+r'\s*$', '',text)
        text=re.sub(r'(?i)(?:commande|mot[- ]clé|expression|pose)\s*[:=]?\s*["«`“]'+re.escape(keyword)+r'["»`”]', 'temporary pose command',text)
    return re.sub(r'\n\s*\n\s*\n','\n\n',text).strip()


def accepted_text(text, settings):
    from journal_content_policy import clean_summary
    text=rememberable(text)
    text=clean_summary(text,settings)
    if not text.strip():
        raise ValueError('Empty summary once the temporary commands are removed; sources kept.')
    return text.strip()


def prepare(job, settings, engine, count):
    """Keep the existing source/output caps; split long messages without loss."""
    from context_budget import estimate, prompt_allocation
    from compaction_context import instruction, source_content, validate_instruction_budget
    validate_instruction_budget(settings, RECOMPACTION_PROMPT.format(target=min(1500, settings['summary_tokens']), limit=settings['summary_tokens']))
    system=instruction(settings, job['tier'])
    previous=rememberable(job['state']['summary']) if job['state'] else ''
    safety=prompt_allocation('local',engine['model'])['reserves']['template_and_safety_margin']
    baseline = None
    keywords = command_keywords()
    def measure(selected):
        nonlocal baseline
        conversation=[{k:v for k,v in row.items() if k!='id'} for row in selected]
        messages=[{'role':'system','content':system},{'role':'user','content':source_content(previous, conversation, job['tier'], job['review'])}]
        stats=count(dict(url=engine['url'],model=engine['model'],messages=messages))
        limit=min(engine['context_length'],stats['context'])
        if baseline is None:
            baseline=count(dict(url=engine['url'],model=engine['model'],messages=[messages[0],{'role':'user','content':source_content(previous, [], job['tier'], job['review'])}]))['tokens']
        base=baseline
        cap=base+int((limit-settings['summary_tokens']-safety-base)*settings['daily_context_ratio']) if job['tier']=='daily' else limit-settings['summary_tokens']-safety
        source_fits=(job['tier']=='daily' or estimate(json.dumps(conversation,ensure_ascii=False))<=settings['source_tokens'])
        return source_fits and stats['tokens']<=cap and stats['tokens']+settings['summary_tokens']+safety<=limit,messages,dict(input_tokens=stats['tokens'],output_tokens=settings['summary_tokens'],context_tokens=limit,safety_tokens=safety,input_capacity_tokens=cap,base_tokens=base)
    rows=[dict(row,text=rememberable(row['text'],keywords)) for row in job['rows']]
    # Offset is against original text, not the sanitized representation.
    if job['offset']:
        rows[0]['text']=rememberable(job['rows'][0]['text'][job['offset']:],keywords)
    low,high,best=1,len(rows),0
    while low<=high:
        mid=(low+high)//2;result=measure(rows[:mid])
        if result[0]:best=mid;chosen=result;low=mid+1
        else:high=mid-1
    if best:
        return dict(messages=chosen[1],stats=chosen[2],ids=[r['id'] for r in rows[:best]],cursor=rows[best-1]['id'],offset=0)
    original=job['rows'][0];remaining=original['text'][job['offset']:]
    low,high,best=1,len(remaining),0
    while low<=high:
        mid=(low+high)//2;result=measure([dict(rows[0],text=rememberable(remaining[:mid],keywords))])
        if result[0]:best=mid;chosen=result;low=mid+1
        else:high=mid-1
    if not best:
        raise ValueError('The instructions, the previous memory and the reserves leave no room for the exchanges; settings kept.')
    return dict(messages=chosen[1],stats=chosen[2],ids=[original['id']],cursor=original['id'],offset=0 if best==len(remaining) else job['offset']+best)


def save_snapshot(db, job, packed, text, settings):
    schema(db)
    state=job['state'] or {}
    cursor,offset=(state.get('cursor',0),state.get('offset',0)) if job['review'] else (packed['cursor'],packed['offset'])
    review,roff=(packed['cursor'],packed['offset']) if job['review'] else (state.get('review_cursor',0),state.get('review_offset',0))
    # Do not resurrect an excluded turn while generation was in flight.
    if job.get('snapshots'):
        # Pyramid level: it covers the raw messages already covered by the lower summaries it condensed.
        roots=set()
        for index in packed['ids']:
            roots.update(r[0] for r in db.execute('SELECT message FROM evolving_journal_sources WHERE snapshot=?',(job['snapshots'][index],)))
    else:
        roots=set(packed['ids'])
    if state:
        roots.update(r[0] for r in db.execute('SELECT message FROM evolving_journal_sources WHERE snapshot=?',(state['id'],)))
    eligible={r[0] for r in db.execute('SELECT id FROM memory_messages')}|{r[0] for r in db.execute('SELECT id FROM purged_messages')}
    if not roots<=eligible:
        raise ValueError('Sources changed or rejected during the summary; no progress.')
    stamp=datetime.now().astimezone().isoformat()
    day=job['day'] if job['review'] or job.get('snapshots') else next(r['day'] for r in job['rows'] if r['id']==packed['cursor'])
    cur=db.execute('INSERT INTO evolving_journal(tier,period,day,cursor,offset,review_cursor,review_offset,summary,policy,created) VALUES(?,?,?,?,?,?,?,?,?,?)', (job['tier'],job['period'],day,cursor,offset,review,roff,text,signature(settings,job['tier']),stamp))
    db.executemany('INSERT INTO evolving_journal_sources VALUES(?,?)',[(cur.lastrowid,n) for n in sorted(roots)])
    if job.get('child'):
        # Same transaction: the child is merged into this revision of its parent.
        db.execute('INSERT OR REPLACE INTO journal_absorbed VALUES(?,?,?,?,?)',(*job['child'],job['tier'],job['period'],stamp))


RECOMPACTION_PROMPT = (
    'The supplied text comes from a previous memory compaction that reached its output limit. '
    'Read that draft again and compact it further, prioritizing essential information. '
    'Aim for about {target} tokens and return a complete memory within {limit} tokens. '
    'Remove less important details or reformulate sentences as needed. '
    'Return only the memory, without an introduction or conclusion. '
    'The draft may end mid-sentence; do not invent its missing continuation.'
)


def recovery_key(job, packed, settings, model):
    value = dict(policy=signature(settings,job['tier']), model=model, tier=job['tier'],
                 period=job['period'], revision=job['review'],
                 state=(job['state'] or {}).get('id'), ids=packed['ids'],
                 cursor=packed['cursor'], offset=packed['offset'])
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def recovery_messages(original, draft, settings):
    from compaction_context import tag, configured_names
    return [original[0], {'role':'user', 'content':
        tag('configured_names', json.dumps(configured_names(), ensure_ascii=False))+'\n\n'+
        tag('recompaction_request', RECOMPACTION_PROMPT.format(target=min(1500, settings['summary_tokens']),
                                  limit=settings['summary_tokens']))+'\n\n'+tag('previous_draft', draft)}]


def run_one(llm_url, model, quiet, closed, debug, settings):
    global _retry_at, _rate_streak
    if time.monotonic()<_retry_at or closed.is_set() or not quiet():return False
    from long_term_memory import database, ROOT
    from llm_scheduler import LLM_SCHEDULER
    from cancellable_work import TurnCancelled
    from llm_request_config import generation_options
    from count_local_context import count
    from http_sessions import http_session
    # Week/month/year summaries are heavy work: only while Mio sleeps (or when run alone).
    heavy=getattr(quiet,'asleep',lambda:True)()
    with database() as db:job=pending(db,settings,heavy=heavy)
    if not job:return False
    pyramid=bool(job.get('snapshots'))
    messages,chunks,finished=[],[],False
    can_continue = getattr(quiet, 'can_continue', quiet)
    try:
        engine=json.loads((ROOT/'settings/components/llm.json').read_text(encoding='utf-8-sig'))
        current=lambda:not closed.is_set()
        with LLM_SCHEDULER.acquire(current,memory=True,quiet=quiet):
            if not quiet() or model!=engine['model']:raise TurnCancelled()
            packed=(prepare_part if pyramid else prepare)(job,settings,engine,count);messages=packed['messages']
            recovery_path = ROOT/'logs/memory-pending-recompaction.json'
            recovery_id = recovery_key(job, packed, settings, model)
            try:
                saved = json.loads(recovery_path.read_text(encoding='utf-8-sig')) if not pyramid else {}
            except (OSError, ValueError):
                saved = {}
            if saved.get('key') == recovery_id and saved.get('draft'):
                messages = recovery_messages(messages, saved['draft'], settings)
                measured = count(dict(url=engine['url'], model=model, messages=messages))
                limit = min(engine['context_length'], measured['context'])
                if measured['tokens'] + settings['summary_tokens'] + packed['stats']['safety_tokens'] > limit:
                    raise ValueError('Recompaction draft exceeds available context; draft and sources retained.')
                debug('local','Saved draft summarized again',tier=job['tier'],day=job['day'])
            debug('local','Journal summary started',tier=job['tier'],day=job['day'],revision=job['review'],sources=len(packed['ids']),**packed['stats'])
            limit_tokens=settings[job['tier']+'_tokens'] if pyramid else settings['summary_tokens']
            payload=dict(generation_options(model),model=model,messages=messages,temperature=0,max_tokens=limit_tokens,stream=True)
            from llm_auth import llm_headers
            with http_session().post(llm_url,json=payload,headers=llm_headers(),stream=True,timeout=(5,15)) as response:
                response.raise_for_status()
                for line in response.iter_lines(chunk_size=1):
                    if not current() or not can_continue() or LLM_SCHEDULER.conversation_waiting():raise TurnCancelled()
                    if not line.startswith(b'data: '):continue
                    data=line[6:].decode('utf-8')
                    if data.strip()=='[DONE]':finished=True;break
                    event=json.loads(data)
                    if event.get('error'):raise ValueError('Server error; sources kept.')
                    for choice in event.get('choices',[]):
                        chunks.append(choice.get('delta',{}).get('content') or '')
                        if choice.get('finish_reason')=='length' and pyramid:
                            # The length is imposed by the program: keep the part up to its last full sentence.
                            chunks=[clip_part(''.join(chunks))];finished=True
                        elif choice.get('finish_reason')=='length':
                            from context_budget import atomic_json
                            draft = ''.join(chunks).strip()
                            if draft:
                                atomic_json(recovery_path, dict(key=recovery_id, draft=draft,
                                    tier=job['tier'], day=job['day'], created=datetime.now().astimezone().isoformat()))
                            raise ValueError('Output limit reached; draft saved for recompaction; source cursor unchanged.')
            if not finished or not current() or not can_continue():raise TurnCancelled()
            text=accepted_text(''.join(chunks),settings)
            with database() as db:
                if not current() or not can_continue():raise TurnCancelled()
                save_snapshot(db,job,packed,text,settings)
            # A committed snapshot advances the cursor, invalidating the saved draft key.
            try:
                recovery_path.unlink(missing_ok=True)
            except OSError:
                logging.warning('Committed compaction draft could not be removed; its key is obsolete.')
        _failures.pop((job['tier'],signature(settings,job['tier'])),None)
        _rate_streak=0
        if job['tier']=='month':
            # A finished month may release the oldest raw chat month (and the compacted summaries).
            try:
                purge_chat()
            except Exception:
                logging.warning('Monthly chat cleanup unavailable; archives kept.',exc_info=True)
        elif pyramid:
            # The merged child is absorbed: it may now leave the disk (rolling, only what is compacted).
            try:
                with database() as db:
                    purge_compacted(db,settings,date.today())
            except Exception:
                logging.warning('Cleanup of summarized memories unavailable; memories kept.',exc_info=True)
        debug('local','Journal summary saved',tier=job['tier'],day=job['day'],revision=job['review'],sources=len(packed['ids']),summary=text)
    except TurnCancelled:
        debug('local','Journal summary paused',tier=job['tier'],reason='Conversation first; sources and position kept')
    except Exception as error:
        from compaction_failure import keep_last
        keep_last(tier=job['tier'],day=job['day'],model=model,messages=messages,response=''.join(chunks),finished=finished,error=error)
        from rate_limit import is_rate_limited, wait_seconds
        key=(job['tier'],signature(settings,job['tier']))
        if is_rate_limited(error):
            # Online quota: wait (Retry-After, else 60 s doubling, 15 min max); not a failure of the level.
            _retry_at=time.monotonic()+wait_seconds(error,_rate_streak);_rate_streak+=1
            logging.warning('Summary %s: online model quota reached (429), retry in %.0f s.',job['tier'],_retry_at-time.monotonic())
        else:
            _retry_at=time.monotonic()+settings['retry_seconds']
            _failures[key]=_failures.get(key,0)+1
            if _failures[key]>=settings['compaction_attempts']:_suspended[job['tier']]=signature(settings,job['tier'])
        logging.warning('Summary %s: %s; archives kept.',job['tier'],error)
        debug('local','Journal summary error',tier=job['tier'],reason=str(error),attempts=_failures.get(key,0))
    return True


def recall_rows(settings):
    from long_term_memory import database
    output=[]
    with database() as db:
        schema(db)
        # Read the latest valid revision of EVERY kept memory (day, week, month, year): a wider level never
        # hides a more detailed one. The output stays bounded by the recall budget (max_results × passage_tokens).
        periods=list(db.execute('SELECT DISTINCT tier,period FROM evolving_journal'))
        priorities={'year':0,'month':1,'week':2,'daily':3}
        for tier,period in sorted(periods,key=lambda item:priorities[item[0]]):
            state=latest(db,tier,period,settings)
            if not state:continue
            from journal_content_policy import clean_summary
            text=clean_summary(rememberable(state['summary']),settings)
            if not text:continue
            for entry in re.split(r'\n\s*\n',text):
                stamp=re.search(r'\b20\d\d-\d\d-\d\d\b',entry)
                day=stamp[0] if stamp else state['day']
                try:date.fromisoformat(day)
                except ValueError:day=state['day']
                output.append(dict(day=day,time=state['created'],names=json.dumps([__import__('compaction_context').configured_names()['assistant']],ensure_ascii=False),quote=entry,tier=tier,period=period,role='consolidated',roots=[]))
        recent=(date.today()-timedelta(days=settings['recent_days']+settings['extra_detail_days']-1)).isoformat()
        day_states={}
        absorbed_days={p for (p,) in db.execute("SELECT child_period FROM journal_absorbed WHERE child_tier='daily'")}
        from journal_content_policy import calendar_fact
        keywords=command_keywords()
        cleaned=_CleanCache(keywords)
        for row in raw_rows(db):
            if row['day'] not in day_states:
                day_states[row['day']]=latest(db,'daily',row['day'],settings)
            state=day_states[row['day']]
            # Raw messages older than the detailed window are left to the summaries (a day absorbed in its week included).
            if row['day']<recent and row['day'] in absorbed_days:continue
            if row['day']<recent and state and (row['id']<state['cursor'] or row['id']==state['cursor'] and not state['offset']):continue
            role=row['speaker'].get('role','user')
            if role=='assistant' and not settings['recall_mio_words']:continue
            text=cleaned.get(row['text'])
            if text and row['speaker'].get('img'):
                text='[Discussion of a supplied image] '+text
            if text and not calendar_fact(text,settings):
                output.append(dict(day=row['day'],time=row['time'],names=json.dumps(row['speaker'].get('names',[]),ensure_ascii=False),quote=text,tier='detail',role=role,roots=[]))
    cleaned.save()
    return output


class _CleanCache:
    """Disposable disk cache of cleaned archive texts for recall.
    Loaded once per search, used in RAM during that search only, then released.
    Emptied automatically when the pose keywords change; the file can be deleted at any time."""
    def __init__(self, keywords):
        self.keywords=keywords
        self.signature=hashlib.sha256(json.dumps(sorted(keywords),ensure_ascii=False).encode()).hexdigest()
        self.known={};self.new={}
        try:
            from long_term_memory import ROOT
            import sqlite3
            self.path=ROOT/'logs/journal-clean-cache.sqlite3'
            self.path.parent.mkdir(parents=True,exist_ok=True)
            from contextlib import closing
            with closing(sqlite3.connect(self.path,timeout=5)) as db, db:
                db.execute('CREATE TABLE IF NOT EXISTS cleaned (key TEXT PRIMARY KEY, signature TEXT NOT NULL, text TEXT NOT NULL)')
                db.execute('DELETE FROM cleaned WHERE signature<>?',(self.signature,))
                self.known=dict(db.execute('SELECT key,text FROM cleaned'))
        except Exception:
            logging.warning('Cleanup disk cache unavailable; full cleanup for this search.',exc_info=True)
            self.path=None

    def get(self, text):
        text=str(text)
        key=hashlib.sha256(text.encode()).hexdigest()
        found=self.known.get(key)
        if found is None:
            found=rememberable(text,self.keywords)
            self.known[key]=found;self.new[key]=found
        return found

    def save(self):
        if self.path is None or not self.new:
            return
        try:
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(self.path,timeout=5)) as db, db:
                db.executemany('INSERT OR REPLACE INTO cleaned VALUES (?,?,?)',[(k,self.signature,v) for k,v in self.new.items()])
        except Exception:
            logging.warning('Cleanup disk cache not saved; no effect on recall.',exc_info=True)
