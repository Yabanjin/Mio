"""Local OpenAI-compatible bridge to the ChatGPT plan, for Mio's own language model.

Mio talks to its language model as to an OpenAI-compatible chat server (LM Studio works that way).
With the "chatgpt_plan" engine, Mio starts this small server on 127.0.0.1 instead: it accepts the
same /v1/chat/completions requests (streamed or not) and forwards them to the ChatGPT plan with the
existing "Sign in with ChatGPT" session (client.py). Chat, memory extraction, summaries and journal
therefore work unchanged. No API key, no fallback to the paid API.

Usage: python openai_bridge.py <port> <model>
"""
import ctypes
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sys
import time

import client

MODEL = ''
# The plan's reasoning is counted inside max_output_tokens: this fixed reserve keeps the requested
# max_tokens for the visible text (memory summaries were cut and failed otherwise).
REASONING_RESERVE = 1024


def headers():
    """Authorization header; the same Windows mutex as client.py guards token rotation."""
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.ReleaseMutex.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    mutex = kernel.CreateMutexW(None, False, 'Local\\MioChatApp.ChatGPTPlan')
    if not mutex:
        raise ValueError('Could not lock the ChatGPT session.')
    if kernel.WaitForSingleObject(mutex, 60000) not in (0, 0x80):
        kernel.CloseHandle(mutex)
        raise ValueError('Another ChatGPT operation is still running.')
    try:
        return client.authorized(client.read())
    finally:
        kernel.ReleaseMutex(mutex)
        kernel.CloseHandle(mutex)


def turn_content(role, content):
    """User screenshots (image_url parts) become Responses input_image parts; Mio only sends them when
    "Send screenshots to this engine" is on (Settings > LLM). Other content stays plain text."""
    if role != 'user' or not isinstance(content, list) or not any(
            isinstance(part, dict) and part.get('type') == 'image_url' for part in content):
        return text_of(content)
    parts = []
    for part in content:
        if not isinstance(part, dict):
            continue
        if part.get('type') == 'text':
            parts.append({'type': 'input_text', 'text': part.get('text', '')})
        elif part.get('type') == 'image_url':
            parts.append({'type': 'input_image', 'image_url': part.get('image_url', {}).get('url', '')})
    return parts


def text_of(content):
    """Message content as plain text (system instructions, replies)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return '\n'.join(part.get('text', '') for part in content if isinstance(part, dict) and part.get('type') == 'text')
    return ''


def responses_body(request):
    """OpenAI chat/completions request -> ChatGPT plan Responses request."""
    instructions = '\n\n'.join(text_of(m.get('content')) for m in request.get('messages', []) if m.get('role') == 'system')
    turns = []
    for m in request.get('messages', []):
        if m.get('role') == 'system':
            continue
        role = 'assistant' if m.get('role') == 'assistant' else 'user'
        turns.append({'role': role, 'content': turn_content(role, m.get('content'))})
    return {'model': request.get('model') or MODEL, 'instructions': instructions, 'input': turns, 'store': False,
            'stream': True, 'reasoning': {'effort': request.get('reasoning_effort') or 'low'}, 'max_output_tokens': int(request.get('max_tokens') or 2048) + REASONING_RESERVE}


def plan_deltas(request):
    """Yield the reply text piece by piece, then ('finish', 'length') if cut at the limit, then one ('usage', dict) item."""
    with client.request('POST', client.RESOURCE + '/responses', headers=headers(), json=responses_body(request), stream=True) as response:
        completed = False
        for line in response.iter_lines():
            if not line.startswith(b'data: ') or line == b'data: [DONE]':
                continue
            event = json.loads(line[6:])
            kind = event.get('type')
            if kind == 'response.output_text.delta':
                yield 'text', event.get('delta', '')
            elif kind == 'response.completed':
                completed = True
                yield 'usage', event.get('response', {}).get('usage', {})
            elif kind == 'response.incomplete' and (event.get('response', {}).get('incomplete_details') or {}).get('reason') == 'max_output_tokens':
                # Cut at the requested length: an OpenAI-compatible "length" finish, not an error (callers keep the text).
                completed = True
                yield 'finish', 'length'
                yield 'usage', event.get('response', {}).get('usage', {}) or {}
            elif kind in ('response.failed', 'response.incomplete', 'error'):
                raise ValueError('ChatGPT response failed or reached a plan limit. Check ChatGPT usage settings.')
        if not completed:
            raise ValueError('ChatGPT did not complete the response.')


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # requests are logged by Mio, not here

    def reply(self, status, value):
        data = json.dumps(value).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.rstrip('/') not in ('/v1/models', '/api/v0/models'):
            return self.reply(404, {'error': 'Not found'})
        try:
            connected = client.status(client.read()).get('connected')
        except Exception:
            connected = False
        # "loaded" only when a ChatGPT account is signed in, so Mio's readiness check fails clearly otherwise.
        rows = [{'id': MODEL, 'object': 'model', 'state': 'loaded' if connected else 'not-loaded'}]
        self.reply(200, {'object': 'list', 'data': rows})

    def do_POST(self):
        if self.path.rstrip('/') != '/v1/chat/completions':
            return self.reply(404, {'error': 'Not found'})
        try:
            request = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
        except ValueError:
            return self.reply(400, {'error': 'Invalid JSON'})
        created, ident = int(time.time()), 'chatcmpl-plan'
        if not request.get('stream'):
            try:
                parts, usage, finish = [], {}, 'stop'
                for kind, value in plan_deltas(request):
                    if kind == 'text':
                        parts.append(value)
                    elif kind == 'finish':
                        finish = value
                    else:
                        usage.update(value)
            except Exception as error:
                return self.reply(502, {'error': {'message': str(error)}})
            return self.reply(200, {'id': ident, 'object': 'chat.completion', 'created': created, 'model': request.get('model') or MODEL,
                                    'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': ''.join(parts)}, 'finish_reason': finish}],
                                    'usage': {'prompt_tokens': usage.get('input_tokens'), 'completion_tokens': usage.get('output_tokens')}})
        self.send_response(200)
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()

        def event(value):
            self.wfile.write(b'data: ' + json.dumps(value).encode('utf-8') + b'\n\n')
            self.wfile.flush()
        try:
            finish = 'stop'
            for kind, value in plan_deltas(request):
                if kind == 'text' and value:
                    event({'id': ident, 'object': 'chat.completion.chunk', 'created': created, 'model': request.get('model') or MODEL,
                           'choices': [{'index': 0, 'delta': {'content': value}, 'finish_reason': None}]})
                elif kind == 'finish':
                    finish = value
            event({'id': ident, 'object': 'chat.completion.chunk', 'created': created, 'model': request.get('model') or MODEL,
                   'choices': [{'index': 0, 'delta': {}, 'finish_reason': finish}]})
        except Exception as error:
            event({'error': {'message': str(error)}})
        self.wfile.write(b'data: [DONE]\n\n')
        self.wfile.flush()


def main():
    global MODEL
    port, MODEL = int(sys.argv[1]), sys.argv[2]
    ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()


if __name__ == '__main__':
    main()
