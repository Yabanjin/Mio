"""Shared display and daily retention policy; full details remain on disk."""
import json
import logging
import re
from pathlib import Path
from datetime import date, timedelta
from logging.handlers import TimedRotatingFileHandler
ROOT = Path(__file__).resolve().parent.parent


def settings():
    value = json.loads((ROOT/'settings/components/logging.json').read_text(encoding='utf-8-sig'))
    for key in ('retention_days','font_increase_points'):
        if type(value.get(key)) is not int or value[key] < (1 if key == 'retention_days' else 0):
            raise ValueError((str(key) + ': whole number required.'))
    if type(value.get('chat_retention_months')) is not int or value['chat_retention_months'] < 2:
        raise ValueError('Conversations kept: 2 months at least (this month and the previous one), whole number.')
    for key in ('month_summaries_kept_months', 'week_summaries_kept_months'):
        if type(value.get(key)) is not int or value[key] < 1:
            raise ValueError((str(key) + ': whole number, 1 month at least.'))
    return value


def detailed():
    """True when "detailed_logs" is on in settings/components/logging.json (troubleshooting only).
    Off: the log files hold warnings and errors, never the conversation or the prompts."""
    global _detailed
    if _detailed is None:
        _detailed = settings().get('detailed_logs') is True
    return _detailed


_detailed = None


def excerpt(text, limit=240):
    """Words of a conversation inside a log line: the words themselves only with detailed logs, else their length."""
    text = str(text or '')
    return text[:limit] if detailed() or not text else f'<{len(text)} characters>'


class LogFilter:
    """Choose the lines of Mio's output worth keeping on disk."""

    def __init__(self):
        self.error = False  # inside an error: its following lines (traceback) are kept too

    def keep(self, line):
        if detailed():
            return True
        if line.startswith('@@MIO_CHAT@@'):
            return False
        if re.match(r'\d{4}-\d\d-\d\d |Traceback ', line):
            self.error = re.search(r'\[(?:WARNING|ERROR|CRITICAL)\]|^Traceback ', line) is not None
        elif line.strip() and not line.startswith((' ', '\t')) and not re.match(r'[\w.]*(?:Error|Exception|Interrupt)\b', line):
            self.error = False
        return self.error


class RollingDays(TimedRotatingFileHandler):
    def getFilesToDelete(self):
        cutoff = date.today()-timedelta(days=settings()['retention_days']-1)
        base = Path(self.baseFilename)
        result = []
        for path in base.parent.glob(base.name+'.????-??-??'):
            try:
                stamp = date.fromisoformat(path.name[-10:])
            except ValueError:
                continue
            if stamp < cutoff:
                result.append(str(path))
        return result


def handler(path):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    result = RollingDays(path,when='midnight',interval=1,backupCount=settings()['retention_days']-1,encoding='utf-8')
    for filename in result.getFilesToDelete():
        Path(filename).unlink(missing_ok=True)
    return result


def display_line(text):
    # Only status lines, never dump JSON payloads or prompts because they contain an error word.
    text = str(text).strip()
    if not text or text.startswith(('@@MIO_CHAT@@','{','[')) and not re.match(r'\[(?:ERROR|WARNING|CRITICAL)\]',text):
        return ''
    match = re.search(r'(?:ERROR|CRITICAL|WARNING|Erreur|erreur|Refus|refus|Échec|échec|Exception|Traceback|[A-Za-z]+Error)\b',text)
    if not match:
        return ''
    return text[:700]+'\n'


def memory_notice(stage, details):
    if not re.search(r'error|invalid|refus|reject|dropped|left out|malformed|cancel|retry',stage,re.I):
        return None
    reason = details.get('reason') or details.get('error')
    if not reason and 'score' in details and 'minimum' in details:
        reason = 'Transcription score '+str(round(details['score']*100,1))+' %; minimum '+str(round(details['minimum']*100,1))+' %.'
    if not reason:
        reason = 'Information not kept.'
    return str(reason)[:700]


_audit = None

def audit(text):
    global _audit
    if not detailed():
        return
    if _audit is None:
        _audit = logging.getLogger('mio.interface.audit')
        _audit.setLevel(logging.INFO)
        _audit.propagate = False
        _audit.addHandler(handler(ROOT/'logs/details/interface-audit.log'))
    _audit.info(str(text).rstrip())


def prune_legacy():
    """Trim legacy chat/audit files once at startup, preserving retained bytes."""
    cutoff = (date.today()-timedelta(days=settings()['retention_days']-1)).isoformat()
    folder = ROOT/'logs/details'
    paths = [folder/'mainapp.log']
    for name in ('llm-context.jsonl', 'memory_extraction.jsonl'):
        paths.extend(folder.glob(name+'*'))
    for path in paths:
        if not path.is_file() or not path.resolve().is_relative_to(folder.resolve()):
            continue
        if re.fullmatch(r'.*\.\d{4}-\d{2}-\d{2}',path.name):
            continue  # Dated rotations are handled by RollingDays.
        try:
            with path.open('r+b') as stream:
                raw = stream.read()
                if '.jsonl' in path.name:
                    kept = []
                    for line in raw.splitlines(keepends=True):
                        try:
                            stamp = str(json.loads(line.decode('utf-8-sig')).get('time',''))[:10]
                        except (ValueError,UnicodeError):
                            stamp = ''
                        if not stamp or stamp >= cutoff:
                            kept.append(line)
                    content = b''.join(kept)
                else:
                    offset, start = 0, None
                    for line in raw.splitlines(keepends=True):
                        plain = line.replace(b'\x00',b'')
                        match = re.search(rb'20\d\d-\d\d-\d\d',plain)
                        stamp = match.group().decode() if match else ''
                        if not stamp:
                            match = re.search(rb'(\d\d)/(\d\d)/(20\d\d)',plain)
                            if match:
                                stamp = '-'.join(part.decode() for part in (match[3],match[2],match[1]))
                        if stamp >= cutoff:
                            start = offset
                            break
                        offset += len(line)
                    if start is None:
                        continue  # Do not discard an undated file by guessing.
                    content = raw[start:]
                if len(content) != len(raw):
                    stream.seek(0)
                    stream.write(content)
                    stream.truncate()
        except OSError:
            logging.warning('Log retention: cleanup unavailable for %s.', path.name)
