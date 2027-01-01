"""One replaceable diagnostic snapshot, never a memory source."""
import logging
from datetime import datetime
from context_budget import ROOT, atomic_json
from log_policy import detailed


def keep_last(*, tier, day, model, messages, response, finished, error):
    try:
        atomic_json(ROOT / 'logs/memory-last-compaction-failure.json', {
            'time': datetime.now().astimezone().isoformat(), 'tier': tier, 'day': day,
            'model': model, 'error': str(error), 'stream_complete': finished,
            **({'response': response, 'messages': messages} if detailed() else {})})  # conversation: detailed logs only
    except Exception:
        logging.warning('Last summary failure: diagnostic not stored.', exc_info=True)
