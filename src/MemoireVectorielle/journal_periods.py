"""Recall passages by vector retrieval and a dedicated learned reranker."""
import hashlib
import json
import logging
import re
import time
import uuid
from datetime import date, datetime, timedelta
from evolving_journal import run_one, recall_rows


def work(settings):
    from long_term_memory import database
    from evolving_journal import pending
    with database() as db:
        job=pending(db,settings)
    return (job['tier'],job['day']) if job else None


def fingerprint():
    from long_term_memory import database
    from reranker_config import load
    with database() as db:
        revisions=db.execute('SELECT tier,period,MAX(id) FROM evolving_journal GROUP BY tier,period ORDER BY tier,period').fetchall()
        stopped=db.execute("SELECT key FROM excluded_messages WHERE reason='stopped' ORDER BY key").fetchall()
    # Today's date is part of the result: relative time labels ("3 weeks ago") stay correct.
    return hashlib.sha256(json.dumps([revisions,stopped,load(),date.today().isoformat()],sort_keys=True).encode()).hexdigest()


def _plural(n, one, many):
    return one if n==1 else f'{n} {many}'


LONGEST_AGO=len('11 months ago')  # longest answer of ago(), in bytes


def ago(tier, period, today=None):
    """Approximate distance in time of a memory, computed at recall: gives the model a time reference."""
    today=today or date.today()
    if tier=='year':
        years=today.year-int(period[:4])
        return 'this year' if years<=0 else 'last year' if years==1 else f'{years} years ago'
    if tier=='month':
        y,m=map(int,period[:7].split('-'));months=(today.year-y)*12+today.month-m
        return 'this month' if months<=0 else 'last month' if months==1 else f'{months} months ago'
    day=date.fromisoformat(period[:10])
    if tier!='week':
        if day==today:return 'today'
        if (today-day).days==1:return 'yesterday'
    weeks=((today-timedelta(days=today.weekday()))-(day-timedelta(days=day.weekday()))).days//7
    if weeks<=0:return 'this week'
    if weeks==1:return 'last week'
    if weeks<=4:return f'{weeks} weeks ago'
    months=(today.year-day.year)*12+today.month-day.month
    if months<12:return _plural(max(months,1),'a month','months')+' ago'
    return _plural(months//12,'a year','years')+' ago'


def row_span(row):
    """(first day, last day) a recalled row covers; None for durable vector facts (never filtered by period)."""
    tier=row.get('tier','detail')
    if tier=='fact':
        return None
    period=row.get('period') or row.get('day') or ''
    try:
        if tier=='year':
            return date(int(period[:4]),1,1),date(int(period[:4]),12,31)
        if tier=='month':
            y,m=map(int,period[:7].split('-'))
            return date(y,m,1),date(y+m//12,m%12+1,1)-timedelta(days=1)
        start=date.fromisoformat(period[:10])
        return (start,start+timedelta(days=6)) if tier=='week' else (start,start)
    except ValueError:
        return None


def heading(row, when=None):
    """Start of a passage. when: text used instead of the relative time (\"yesterday\"), which changes with the date."""
    label=(lambda tier,period: f' ({ago(tier,period)})') if when is None else (lambda tier,period: when)
    if row.get('role')=='consolidated':
        tier=row.get('tier','daily')
        period=row.get('period') or row['day']
        if tier=='year':return f"Memory of the year {period[:4]}{label('year',period)}: "
        if tier=='month':return f"Memory of the month {period[:7]}{label('month',period)}: "
        if tier=='week':return f"Memory of the week of {period}{label('week',period)}: "
        return f"Memory of {row['day']}{label('daily',row['day'])}: "
    names=', '.join(json.loads(row['names'])) or 'unknown speaker'
    who=names+' (her own words)' if row.get('role')=='assistant' else names
    try:
        return f"{row['day']}{label('daily',row['day'])}, {who}: "
    except (ValueError, TypeError):
        return (row['day']+', ' if row.get('day') else '')+who+': '  # Memory without a usable date.


def split_passages(row,maximum):
    """Split for context length only; relevance is never decided here.

    Cut as if the relative time had its longest form: a passage keeps the same words every day."""
    from context_budget import estimate
    prefix=heading(row,' ('+'x'*LONGEST_AGO+')')
    if estimate(prefix+'\n')>=maximum:
        return []
    output=[]
    for paragraph in re.split(r'\n\s*\n',row['quote']):
        words=paragraph.split()
        current=''
        for word in words:
            candidate=(current+' '+word).strip()
            if estimate(prefix+candidate+'\n')<=maximum:
                current=candidate
                continue
            if current:output.append(prefix+current);current=''
            # Unusually long uninterrupted strings are split without dropping text.
            while word and estimate(prefix+word+'\n')>maximum:
                low,high,best=1,len(word),0
                while low<=high:
                    mid=(low+high)//2
                    if estimate(prefix+word[:mid]+'\n')<=maximum:best=mid;low=mid+1
                    else:high=mid-1
                if not best:break
                output.append(prefix+word[:best]);word=word[best:]
            current=word
        if current:output.append(prefix+current)
    return [text[len(prefix):] for text in output]


def passages_of(rows, maximum):
    """Passages to search, each once. 'text' is what Mio reads, with its relative time; 'stable' is the same
    without it, for the vectors: they stay valid when \"yesterday\" becomes \"last week\"."""
    passages=[];seen=set()
    for row in rows:
        span=row_span(row);shown,stable=heading(row),heading(row,'')
        for words in split_passages(row,maximum):
            key=' '.join((shown+words).casefold().split())
            if key not in seen:
                passages.append(dict(text=shown+words,stable=stable+words,day=row['day'],role=row['role'],span=span,tier=row.get('tier','detail')));seen.add(key)
    return passages


_prepared=None
_prepare_after=0.0


def prepare(sleeping, closed):
    """While Mio sleeps: vectors of the new memories and loading of the reranker, so that no question waits for them."""
    global _prepared,_prepare_after
    from long_term_memory import config,database
    settings=config()
    if not settings['enabled'] or not sleeping() or time.monotonic()<_prepare_after:
        return
    try:
        with database() as db:
            last=db.execute('SELECT MAX(id) FROM messages').fetchone()[0]
        state=(fingerprint(),last)
        _prepare_after=time.monotonic()+15  # the worker loops often: look for new memories four times a minute
        if state==_prepared:
            return
        from journal_semantic import prepare as prepare_vectors
        from memory_reranker import rank
        from reranker_config import load
        passages=passages_of(recall_rows(settings),load()['passage_tokens'])
        if prepare_vectors([p['stable'] for p in passages],lambda:sleeping() and not closed.is_set()):
            if passages and sleeping():
                rank('memory',[passages[0]['text']])
            _prepared=state
    except Exception:
        _prepare_after=time.monotonic()+300
        logging.warning('Memory preparation postponed; searches still work, the first one may be slower.',exc_info=True)


def read(value, *, randomized=False, require_match=False, previous_reply='', profile_mode=None, recent_first=False):
    from long_term_memory import config
    from context_budget import estimate
    from reranker_config import load
    from identity_settings import PRIMARY_MODE
    from vector_memory_client import recall
    from journal_semantic import hybrid_shortlist
    from memory_reranker import rank
    started = phase_started = time.perf_counter()
    trace = uuid.uuid4().hex[:8]
    def phase(name):
        nonlocal phase_started
        now = time.perf_counter()
        logging.info('Memory timing %s: %s %.3f s; elapsed %.3f s.',
                     trace, name, now-phase_started, now-started)
        phase_started = now
    settings=config();limits=load()
    query=value.get('q','').strip();wanted=value.get('day','')
    if not query and wanted:query='What do you remember of our talks on'+wanted+' ?'
    if not query:
        revision = fingerprint()
        phase('no query / total')
        return dict(text='',days=[],keywords=[],items=[],revision=revision)
    # Time period FIRST: an explicit day, or Mio's engine reads it from the message (any language);
    # the search then looks only inside that period. No period -> the whole memory.
    interval=(date.fromisoformat(wanted),)*2 if wanted else None
    level='daily' if wanted else None
    if not interval and settings.get('period_recall_enabled'):
        code=''
        try:
            interval,code=__import__('period_extract').extract(value.get('q',''),settings['period_timeout_seconds'])
        except Exception as error:
            code=f'(unavailable: {type(error).__name__})'
        # The period also chooses the level of memory to look at first: day, week, month or year.
        level={'D':'daily','W':'week','M':'month','C':'month','Y':'year'}.get(code[:1]) if interval else None
        logging.info('Memory period from Mio engine: code %s, interval %s, level %s.',code,interval,level)
        phase('period from Mio engine')
    revision=fingerprint()
    rows=recall_rows(settings)
    # The current message and last answer are not new memories to echo back.
    current=' '.join(value.get('q','').casefold().split())
    previous=' '.join(previous_reply.casefold().split())
    rows=[row for row in rows if ' '.join(row['quote'].casefold().split()) not in (current,previous)]
    phase('journal read and eligibility')
    # No recent-chat shortcut any more (user decision, 9 Dec. 2026): the period read by Mio's engine
    # decides where to search; today's messages are found through D0 / D-1 like any other period.
    if not interval:
        # Durable vector facts have no period: only for searches without a period.
        facts=recall(query,profile_mode or PRIMARY_MODE,provider='local')
        from recognition_config import validate
        from context_budget import ROOT
        manual=validate(json.loads((ROOT/'MainApp/config/contexte_reconnaissance.json').read_text(encoding='utf-8-sig'))).get('person_birth_dates',{})
        for fact in facts:
            if fact.get('property')=='birth_date' and str(fact.get('entity','')).casefold() in {name.casefold() for name in manual}:
                continue
            day=datetime.fromtimestamp(fact['created_at']).date().isoformat() if fact.get('created_at') else ''
            rows.append(dict(day=day,names=json.dumps([fact.get('entity') or 'unknown speaker']),
                             quote=fact['fact'],role='vector',tier='fact'))
    phase('vector facts lookup' if not interval else 'vector facts skipped (period search)')
    passages=passages_of(rows,limits['passage_tokens'])
    phase('passage preparation')
    def choose(pool,limit=None,threshold=True):
        limit=limits['max_results'] if limit is None else limit
        candidates=hybrid_shortlist(pool,query,limits['candidate_pool']) if pool and limit>0 else []
        if not candidates:
            return [],0
        scores=rank(query,[item['text'] for item in candidates])
        ranked=sorted(zip(scores,candidates),key=lambda pair:pair[0],reverse=True)
        return [dict(item,score=score) for score,item in ranked if not threshold or score>=limits['min_score']][:limit],len(candidates)
    if interval:
        # Strict: only memories overlapping the period given by the model. The summary of the matching level
        # (day / week / month / year; the level above if it was absorbed) comes first, always, up to half the
        # places; the other places go to the rest of that period, ranked by relevance.
        low,high=interval
        inside=[p for p in passages if p['span'] and p['span'][0]<=high and p['span'][1]>=low]
        levels=['daily','week','month','year'];primary=[]
        # The matching level first; if it does not exist yet (current week or month), the levels below inside the
        # period (its days, its weeks); then one level up at most (a whole year is not a memory of "yesterday").
        order=([level]+levels[:levels.index(level)][::-1]+levels[levels.index(level)+1:levels.index(level)+2]) if level in levels else []
        for tier in order:
            primary=[p for p in inside if p['tier']==tier]
            if primary:
                break
        # The summary goes in as one block, in its own order (no ranking, no threshold), up to half the places.
        first=[dict(p,score=None) for p in primary[:max(1,limits['max_results']//2)]]
        # Raw messages and summaries of the allowed levels only: a wider summary (the year for "yesterday") is not used.
        rest=[p for p in inside if p not in primary and (p['tier'] in order or p['tier'] not in levels)]
        # The other places are always filled from the period: best matches first, no minimum score; then in order.
        others,count=choose(rest,limits['max_results']-len(first),threshold=False)
        for p in rest:
            if len(first)+len(others)>=limits['max_results']:
                break
            if p['text'] not in {o['text'] for o in others}:
                others.append(dict(p,score=None))
        selected,count=first+others,count+len(first)+len(others)
        logging.info('Memory period %s..%s (level %s): %s passages inside, %s from the %s summary, %s others.',
                     low,high,level,len(inside),len(first),primary[0]['tier'] if primary else 'no',len(others))
    else:
        selected,count=choose(passages)
    phase('hybrid shortlist and model ranking')
    if not count:
        logging.info('Memory timing %s: total %.3f s; no candidates.', trace, time.perf_counter()-started)
        return dict(text='',days=[],keywords=[],items=[],revision=revision)
    candidates=range(count)
    for item in selected:
        item['span']=[d.isoformat() for d in item['span']] if item['span'] else None
    text='\n'.join(item['text'] for item in selected)
    assert all(estimate(item['text']+'\n')<=limits['passage_tokens'] for item in selected)
    assert estimate(text)<=limits['max_results']*limits['passage_tokens']
    phase('selection and injection text preparation')
    logging.info('Memory timing %s: total %.3f s; passages=%s candidates=%s selected=%s.',
                 trace, time.perf_counter()-started, len(passages), len(candidates), len(selected))
    logging.info('Learned memory recall: %s candidates, %s selected, %s tokens; model scores %s.',
                 len(candidates),len(selected),estimate(text),[None if item['score'] is None else round(item['score'],3) for item in selected])
    return dict(text=text,days=sorted({item['day'] for item in selected}),keywords=[],items=selected,revision=revision)
