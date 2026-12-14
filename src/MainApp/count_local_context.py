"""Use the loaded model's template and tokenizer, without loading another model."""
import json
import sys
import atexit
import threading
from functools import partial
from urllib.parse import urlsplit
import lmstudio as lms
import lmstudio._ws_impl as lms_websocket
from httpx_ws import aconnect_ws

_lock = threading.Lock()
_client = None
_host = None
_receive_bytes = 65536
lms.set_sync_api_timeout(5)


def close_client():
    global _client, _host
    if _client is not None:
        _client.close()
    _client = None
    _host = None


atexit.register(close_client)


def count(request):
    """Reuse one connection in Mio's process; always count the current payload.
    LM Studio engine: exact count with the loaded model. Any other engine chosen for Mio
    (memory follows Mio's engine): same estimate as the chat, context from the LLM page."""
    global _client, _host, _receive_bytes
    from context_budget import ROOT, estimate, read_json
    engine = read_json(ROOT / 'settings/components/llm.json')
    if engine.get('engine', 'lmstudio') != 'lmstudio':
        messages = request['messages']
        text = '\n'.join(str(m.get('content', '')) for m in messages)
        return {'tokens': estimate(text) + 12 * len(messages) + 32, 'context': int(engine['context_length'])}
    with _lock:
        try:
            host = urlsplit(request['url']).netloc
            # SDK 1.5 uses httpx-ws's 64 KiB default, too small for full-context
            # rendered prompts/token arrays. Resize transport only, never tokens.
            needed = max(65536,8*len(json.dumps(request['messages'],ensure_ascii=False).encode('utf-8')))
            if _client is None or host != _host or needed > _receive_bytes:
                close_client()
                # Size limit only (not preallocated): headroom avoids reconnecting each turn as the prompt grows.
                _receive_bytes = max(_receive_bytes,2*needed)
                lms_websocket.aconnect_ws = partial(aconnect_ws,max_message_size_bytes=_receive_bytes)
                _client = lms.Client(host)
                _host = host
            model = next(m for m in _client.llm.list_loaded() if m.identifier == request['model'])
            chat = lms.Chat.from_history({'messages': request['messages']})
            rendered = model.apply_prompt_template(chat)
            return {'tokens': len(model.tokenize(rendered)), 'context': model.get_context_length()}
        except Exception:
            close_client()
            raise

if __name__ == '__main__':
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8')
    request = json.load(sys.stdin)
    print(json.dumps(count(request)))
