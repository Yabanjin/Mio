"""Local trace of the requests sent to the language model; written only with detailed logs."""
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from log_policy import detailed, handler as rolling_handler
from pathlib import Path


LOGGER = logging.getLogger('mio.llm_context')
LOGGER.setLevel(logging.INFO)
LOGGER.propagate = False


def record(kind, request_id, **fields):
    if not detailed():
        return
    try:
        if not LOGGER.handlers:
            path = Path(__file__).resolve().parent.parent / 'logs/details/llm-context.jsonl'
            path.parent.mkdir(parents=True, exist_ok=True)
            handler = rolling_handler(path)
            handler.setFormatter(logging.Formatter('%(message)s'))
            LOGGER.addHandler(handler)
        LOGGER.info(json.dumps({'time': datetime.now(timezone.utc).isoformat(), 'pid': os.getpid(),
                                'kind': kind, 'request_id': request_id, **fields}, ensure_ascii=False))
    except (OSError, ValueError, TypeError):
        logging.exception('Could not log the local LLM context.')


def request(payload, generation):
    request_id = uuid.uuid4().hex
    record('request', request_id, generation=generation, payload=payload)
    return request_id
