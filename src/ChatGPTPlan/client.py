"""Official public-client OAuth, isolated from API keys and Codex sessions."""
import base64
import ctypes
from ctypes import wintypes
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import sys
import time
from urllib.parse import parse_qs, urlencode, urlsplit
import uuid
import webbrowser
import jwt
import requests

AUTH = 'https://auth.openai.com'
RESOURCE = 'https://api.openai.com/v1'
SCOPE = 'openid profile email offline_access resource.invoke chatgpt.tokens.use.direct'
FOLDER = Path(os.environ['LOCALAPPDATA']) / 'MioChatApp/ChatGPTPlan'


class Blob(ctypes.Structure):
    _fields_ = [('size', wintypes.DWORD), ('data', ctypes.POINTER(ctypes.c_ubyte))]


def protect(data, decrypt=False):
    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    if decrypt:
        success = ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output))
    else:
        success = ctypes.windll.crypt32.CryptProtectData(ctypes.byref(source), 'Mio Chat App', None, None, None, 1, ctypes.byref(output))
    if not success:
        raise ValueError('Windows could not protect or unlock the ChatGPT credentials.')
    try:
        return ctypes.string_at(output.data, output.size)
    finally:
        ctypes.windll.kernel32.LocalFree(output.data)


def read():
    path = FOLDER / 'accounts.dpapi'
    if path.exists():
        return json.loads(protect(path.read_bytes(), decrypt=True))
    return {'host': 'urn:uuid:' + str(uuid.uuid4()), 'accounts': {}, 'active': None}


def save(state):
    FOLDER.mkdir(parents=True, exist_ok=True)
    temporary = FOLDER / ('accounts.' + secrets.token_hex(8) + '.tmp')
    temporary.write_bytes(protect(json.dumps(state).encode('utf-8')))
    os.replace(temporary, FOLDER / 'accounts.dpapi')


def request(method, url, **kwargs):
    try:
        response = requests.request(method, url, timeout=(10, 90), allow_redirects=False, **kwargs)
    except requests.RequestException:
        raise ValueError('ChatGPT network connection failed or timed out.') from None
    if response.status_code != 200:
        response.close()
        raise ValueError('ChatGPT request failed (HTTP %s). Check access, connection and plan limits.' % response.status_code)
    return response


def discovery():
    value = request('GET', AUTH + '/.well-known/openid-configuration').json()
    if value.get('issuer') != AUTH:
        raise ValueError('Unexpected OpenAI identity issuer.')
    return value


def official_endpoint(value):
    parsed = urlsplit(value)
    if parsed.scheme != 'https' or parsed.hostname != 'auth.openai.com' or parsed.username or parsed.password:
        raise ValueError('Unexpected OpenAI identity endpoint.')
    return value


def tokens(form):
    value = request('POST', AUTH + '/api/accounts/oauth/token', data=form).json()
    if not value.get('access_token'):
        raise ValueError('ChatGPT did not return an access token.')
    value['expires_at'] = time.time() + int(value.get('expires_in', 0))
    return value


def login(state, account_id):
    previous = state['accounts'].get(account_id) if account_id else None
    client = previous['client_id'] if previous else 'dynamic_agent_client'
    nonce, csrf, verifier = (secrets.token_urlsafe(40) for _ in range(3))
    received = {}

    class Callback(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            parsed = urlsplit(self.path)
            query = parse_qs(parsed.query)
            if parsed.path != '/auth/callback' or not secrets.compare_digest(query.get('state', [''])[0], csrf):
                self.send_error(400, 'Invalid callback')
                return
            received.update({key: values[0] for key, values in query.items()})
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.end_headers()
            self.wfile.write(b'Return to Mio Chat App to see the connection result. You can close this tab.')

    save(state)  # Persist host identity before opening the browser.
    with HTTPServer(('127.0.0.1', 0), Callback) as server:
        server.timeout = 1
        redirect = 'http://127.0.0.1:%s/auth/callback' % server.server_port
        params = {'client_id': client, 'ext_agent_host_id': state['host'], 'response_type': 'code',
                  'redirect_uri': redirect, 'scope': SCOPE, 'resource': RESOURCE, 'state': csrf,
                  'nonce': nonce, 'code_challenge_method': 'S256',
                  'code_challenge': base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')}
        if previous:
            if previous.get('id_token'):
                params['id_token_hint'] = previous['id_token']
            if previous.get('email'):
                params['login_hint'] = previous['email']
        else:
            params['agent_name_hint'] = 'Mio Chat App'
        if not webbrowser.open(AUTH + '/api/accounts/authorize?' + urlencode(params)):
            raise ValueError('Could not open the system browser for ChatGPT sign-in.')
        deadline = time.monotonic() + 300
        while not received and time.monotonic() < deadline:
            server.handle_request()
    if not received or received.get('error') or not received.get('code'):
        raise ValueError('ChatGPT sign-in cancelled, declined or timed out.')
    issued = received.get('client_id', client)
    if issued == 'dynamic_agent_client' or (previous and issued != client):
        raise ValueError('ChatGPT registration did not return the expected client ID.')
    value = tokens({'grant_type': 'authorization_code', 'client_id': issued, 'code': received['code'],
                    'code_verifier': verifier, 'redirect_uri': redirect, 'resource': RESOURCE})
    info = discovery()
    key = jwt.PyJWKClient(official_endpoint(info['jwks_uri'])).get_signing_key_from_jwt(value['id_token'])
    identity = jwt.decode(value['id_token'], key.key, algorithms=['RS256'], audience=issued, issuer=AUTH,
                          options={'require': ['exp', 'iat', 'sub', 'aud', 'iss', 'nonce']})
    if not secrets.compare_digest(identity['nonce'], nonce) or (previous and identity['sub'] != previous['sub']):
        raise ValueError('Unexpected ChatGPT account identity.')
    if 'chatgpt.tokens.use.direct' not in value.get('scope', '').split():
        raise ValueError('ChatGPT plan usage was not authorized. Reconnect and allow it in ChatGPT.')
    registration = issued + ':' + identity['sub']
    value.update(client_id=issued, sub=identity['sub'], email=identity.get('email', 'ChatGPT account'))
    state['accounts'][registration] = value
    state['active'] = registration
    save(state)
    return status(state)


def status(state):
    active = state['accounts'].get(state['active'], {})
    return {'ok': True, 'connected': bool(active.get('refresh_token') or active.get('access_token')),
            'active': state['active'], 'email': active.get('email', ''),
            'accounts': [{'id': key, 'label': value.get('email', 'Account') + ' / ' + value['client_id'][-8:]}
                         for key, value in state['accounts'].items()]}


def authorized(state):
    account = state['accounts'].get(state['active'], {})
    if not account.get('access_token'):
        raise ValueError('Continue with ChatGPT in GPT settings first.')
    if account.get('expires_at', 0) < time.time() + 60:
        if not account.get('refresh_token'):
            raise ValueError('ChatGPT session expired. Reconnect in GPT settings.')
        refreshed = tokens({'grant_type': 'refresh_token', 'client_id': account['client_id'],
                            'refresh_token': account['refresh_token'], 'resource': RESOURCE})
        if 'scope' in refreshed and 'chatgpt.tokens.use.direct' not in refreshed['scope'].split():
            raise ValueError('ChatGPT plan permission is no longer granted.')
        account.update(refreshed)
        save(state)
    return {'Authorization': 'Bearer ' + account['access_token']}


def perform(action, payload, state):
    if action == 'status':
        return status(state)
    if action == 'login':
        return login(state, payload.get('account'))
    if action == 'select':
        if payload['account'] not in state['accounts']:
            raise ValueError('Unknown ChatGPT account.')
        state['active'] = payload['account']
        save(state)
        return status(state)
    if action == 'logout':
        account = state['accounts'].get(state['active'], {})
        revoked = not account.get('refresh_token')
        try:
            if not revoked:
                endpoint = official_endpoint(discovery()['revocation_endpoint'])
                request('POST', endpoint, data={'token': account['refresh_token'], 'token_type_hint': 'refresh_token',
                                               'client_id': account['client_id']}).close()
                revoked = True
        except Exception:
            revoked = False
        finally:
            for field in ('access_token', 'refresh_token', 'id_token', 'expires_at'):
                account.pop(field, None)
            save(state)
        return dict(status(state), revoked=revoked,
                    warning='' if revoked else 'Disconnected locally. Remote revocation was not confirmed; disconnect Mio in ChatGPT settings.')
    headers = authorized(state)
    if action == 'count':
        body = {'model': payload['model'], 'instructions': payload['instruction'], 'input': payload['messages']}
        with requests.post(RESOURCE + '/responses/input_tokens', headers=headers, json=body,
                           timeout=(3, 8), allow_redirects=False) as response:
            if response.status_code != 200:
                return {'ok': True, 'input_tokens': None}
            return {'ok': True, 'input_tokens': response.json().get('input_tokens')}
    if action == 'models':
        catalog = request('GET', RESOURCE + '/models', headers=headers).json()
        return {'ok': True, 'models': [{'slug': item['slug'], 'name': item.get('display_name', item['slug']),
                                        'levels': [level.get('effort') for level in item.get('supported_reasoning_levels') or []
                                                   if isinstance(level, dict)],
                                        'default': item.get('default_reasoning_level')}
                                     for item in catalog.get('models', []) if item.get('visibility') == 'list']}
    if action != 'reply':
        raise ValueError('Unknown ChatGPT operation.')
    body = {'model': payload['model'], 'instructions': payload['instruction'], 'input': payload['messages'],
            'store': False, 'stream': True, 'reasoning': {'effort': payload.get('effort') or 'low'}, 'max_output_tokens': payload.get('max_output_tokens', 2048)}
    usage = {}
    text, completed = [], False
    with request('POST', RESOURCE + '/responses', headers=headers, json=body, stream=True) as response:
        for line in response.iter_lines():
            if not line.startswith(b'data: '):
                continue
            if line == b'data: [DONE]':
                continue
            event = json.loads(line[6:])
            kind = event.get('type')
            if kind == 'response.output_text.delta':
                text.append(event.get('delta', ''))
            elif kind == 'response.completed':
                completed = True
                usage = event.get('response', {}).get('usage', {})
            elif kind in ('response.failed', 'response.incomplete', 'error'):
                raise ValueError('ChatGPT response failed or reached a plan limit. Check ChatGPT usage settings.')
    if not completed or not ''.join(text).strip():
        raise ValueError('ChatGPT did not complete a text response.')
    return {'ok': True, 'text': ''.join(text).strip(), 'usage': usage}


def main():
    # One Windows mutex serializes token rotation across interface/engine processes.
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateMutexW.restype = wintypes.HANDLE
    kernel.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.ReleaseMutex.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    mutex = kernel.CreateMutexW(None, False, 'Local\\MioChatApp.ChatGPTPlan')
    if not mutex:
        raise ValueError('Could not lock the ChatGPT session.')
    acquired = kernel.WaitForSingleObject(mutex, 330000)
    if acquired not in (0, 0x80):
        kernel.CloseHandle(mutex)
        raise ValueError('Another ChatGPT operation is still running.')
    try:
        return perform(sys.argv[1], json.load(sys.stdin), read())
    finally:
        kernel.ReleaseMutex(mutex)
        kernel.CloseHandle(mutex)


if __name__ == '__main__':
    sys.stdin.reconfigure(encoding='utf-8')
    try:
        result = main()
    except ValueError as error:
        # Only our deliberately sanitized errors; parser/JWT errors stay generic.
        result = {'ok': False, 'error': str(error) if type(error) is ValueError else 'ChatGPT authorization failed.'}
    except Exception:
        result = {'ok': False, 'error': 'ChatGPT operation failed. Reconnect or check access and network.'}
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))
