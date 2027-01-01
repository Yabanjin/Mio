"""Explicit online text/search and WAV speech requests with bounded timeouts.

The shared main/family prompt and provider prompt are supplied by the caller.
Only supplied conversation text is sent. No local memories, camera data or
microphone recordings are read by this module. No automatic paid retries.
"""
import base64
import io
import json
import logging
import os
import re
import threading
import time
import wave
from pathlib import Path
from urllib.parse import urlsplit
import requests
from online_credentials import read_key
import llm_effort
from online_routing import validate_provider

GOOGLE = 'https://generativelanguage.googleapis.com/v1beta/interactions'
OPENAI = 'https://api.openai.com/v1/'
REPLY_TOKENS = 2048  # room of one reply, thinking included
_gemini_warmup_lock = threading.Lock()


def prepare_gemini(config):
    """One best-effort request on selection; never blocks a conversation."""
    if not _gemini_warmup_lock.acquire(blocking=False):
        return
    snapshot = dict(config)

    def run():
        started = time.monotonic()
        logger = logging.getLogger(__name__)
        try:
            result = post('gemini', snapshot, GOOGLE, {
                'model': snapshot['llm_model'],
                'input': 'Reply with only OK.',
                'store': False,
            })
            logger.info('Gemini preparation finished in %.2f s; completed=%s.',
                        time.monotonic() - started, result.get('status') == 'completed')
        except Exception as error:
            # No response body, credentials, chat event, history or retry.
            logger.warning('Gemini preparation failed after %.2f s (%s).',
                           time.monotonic() - started, type(error).__name__)
        finally:
            _gemini_warmup_lock.release()

    try:
        threading.Thread(target=run, name='Gemini-Preparation', daemon=True).start()
    except Exception:
        _gemini_warmup_lock.release()
        logging.getLogger(__name__).warning('Gemini preparation could not start.')


class ProviderRequestError(ValueError):
    """Sanitized request failure safe to show in the chat."""


def spoken_text(text):
    """Citation markers/URLs stay in the chat, not in the spoken narration."""
    text = re.sub(r'\ue200.*?\ue201', '', text, flags=re.DOTALL)
    text = re.sub(r'\[([^\]]+)\]\(https?://[^\s)]+\)', r'\1', text)
    text = re.sub(r'\[\d+\]', '', text)
    return re.sub(r'https?://\S+', '', text).strip()


def configuration(root, provider, speech_output=True, verify_connection=True):
    if provider not in ('gpt', 'gemini'):
        raise ValueError('Unknown online provider')
    value = json.loads((Path(root) / 'settings/online' / (provider + '.json')).read_text(encoding='utf-8-sig'))
    validate_provider(value)
    if not value['enabled']:
        raise ValueError('This online provider is disabled. Enable it in Customize or Services first.')
    if provider == 'gpt' and value.get('connection_mode') == 'chatgpt_plan':
        from chatgpt_plan import invoke
        if not value.get('chatgpt_model', '').strip():
            raise ValueError('Load the ChatGPT account models and select one in GPT settings first.')
        if value['tts_source'] != 'local':
            raise ValueError('ChatGPT plan mode requires local Mio speech. No paid API speech fallback is used.')
        if verify_connection and not invoke('status')['connected']:
            raise ValueError('Continue with ChatGPT in GPT settings first.')
        return value
    remote_speech = speech_output and value['tts_source'] == 'provider'
    required = ('llm_model', 'tts_model', 'tts_voice') if remote_speech else ('llm_model',)
    if not all(value[k].strip() for k in required):
        raise ValueError('Enter the reply model API ID in Customize. API speech also needs its speech model ID and voice name.')
    if not credential(provider, value):
        raise ValueError('Save an API key in Customize or set its environment variable first.')
    return value


def credential(provider, config):
    return read_key(provider) or os.environ.get(config['api_key_environment'], '').strip()


def post(provider, config, url, payload, audio=False):
    key = credential(provider, config)
    if not key:
        raise ValueError('Missing API key. Configure this provider in Customize.')
    headers = {'Authorization': 'Bearer ' + key} if provider == 'gpt' else {'x-goog-api-key': key}
    try:
        with requests.post(url, json=payload, headers=headers, timeout=(10, 90),
                           allow_redirects=False) as response:
            if response.status_code != 200:
                # Never expose response bodies, request headers or credentials in logs.
                advice = {401: 'Check the saved API key.', 403: 'Check API access permissions.',
                          404: 'Check the model ID and its availability.',
                          429: 'Provider quota or rate limit reached. Try later.',
                          503: 'Provider temporarily unavailable or overloaded. Try again later.'}.get(
                              response.status_code, 'Provider request failed. Try later or check model access.')
                raise ProviderRequestError(f'{provider.upper()} request failed (HTTP {response.status_code}). ' + advice)
            if audio:
                return response.content
            try:
                return response.json()
            except ValueError:
                raise ProviderRequestError(f'{provider.upper()} returned an invalid JSON response.') from None
    except requests.Timeout:
        raise ProviderRequestError(f'{provider.upper()} request timed out (connection limit 10s, response limit 90s). '
                         'Try again or select another available model.') from None
    except requests.RequestException:
        raise ProviderRequestError(f'{provider.upper()} network connection failed. Check connectivity.') from None


def sources_for(parts):
    sources = []
    seen = set()
    for part in parts:
        for annotation in part.get('annotations', []):
            url = annotation.get('url', '')
            if not isinstance(url, str):
                continue
            try:
                parsed = urlsplit(url)
            except ValueError:
                continue
            if (annotation.get('type') == 'url_citation' and parsed.scheme in ('https', 'http')
                    and parsed.hostname and not parsed.username and not parsed.password and url not in seen):
                seen.add(url)
                sources.append({'url': url, 'title': annotation.get('title') or parsed.hostname})
    return sources


def model_parts(result):
    return [part for step in result.get('steps', []) if step.get('type') == 'model_output'
            for part in step.get('content', [])]


def cited_text(parts, sources, provider):
    """Attach stable source numbers before name normalization changes indices."""
    numbers = {source['url']: index + 1 for index, source in enumerate(sources)}
    texts = []
    for part in parts:
        text = part.get('text', '')
        inserts = {}
        for annotation in part.get('annotations', []):
            number = numbers.get(annotation.get('url'))
            end = annotation.get('end_index')
            if not number or type(end) is not int or end < 0:
                continue
            if provider == 'gemini':
                end = len(text.encode('utf-8')[:end].decode('utf-8', errors='ignore'))
            if end <= len(text):
                inserts.setdefault(end, set()).add(number)
        for end in sorted(inserts, reverse=True):
            marker = ''.join(f'[{n}]' for n in sorted(inserts[end]))
            text = text[:end] + marker + text[end:]
        # OpenAI's private citation glyphs are replaced by the source numbers.
        texts.append(re.sub(r'\ue200.*?\ue201', '', text, flags=re.DOTALL))
    return '\n'.join(texts).strip()


def visual_content(provider, parts):
    """Chat screenshots (text and image_url parts, as prepared by chat_images) in the provider's format."""
    result = []
    for part in parts:
        if part.get('type') == 'text':
            result.append({'type': 'input_text' if provider == 'gpt' else 'text', 'text': part['text']})
            continue
        url = part['image_url']['url']
        if provider == 'gpt':  # OpenAI Responses (API and ChatGPT plan)
            result.append({'type': 'input_image', 'image_url': url})
        else:  # Gemini Interactions: inline base64 image content
            mime, data = url[5:].split(';base64,', 1)
            result.append({'type': 'image', 'data': data, 'mime_type': mime})
    return result


def page_engine(provider, config):
    """Engine name of an assistant page, as in Mio's own settings (llm.json)."""
    if provider == 'gpt':
        return 'chatgpt_plan' if config.get('connection_mode') == 'chatgpt_plan' else 'openai_api'
    return 'gemini_api'


def page_model(config):
    return config.get('chatgpt_model', '') if config.get('connection_mode') == 'chatgpt_plan' else config['llm_model']


def reply(provider, config, instruction, messages, purpose='conversation', visual=None):
    """visual = (parts, image_tokens): screenshots for the newest user message, or None."""
    import context_budget
    tools = ([{'type': 'web_search' if provider == 'gpt' else 'google_search'}]
             if config.get('web_search') and config.get('connection_mode') != 'chatgpt_plan' else None)
    output_tokens = config['_extraction_max_tokens'] if purpose == 'extraction' else REPLY_TOKENS
    engine = page_engine(provider, config)
    effort = llm_effort.chosen(config, engine, page_model(config)) if purpose == 'conversation' else ''
    # Text is counted as before; images are counted from their prepared views (never from base64 text).
    budget = context_budget.online_check(provider, config, instruction, messages, tools, purpose,
                                         image_tokens=visual[1] if visual else 0)
    if visual:
        newest = max(i for i, m in enumerate(messages) if m['role'] == 'user')
        messages = [dict(m) for m in messages]
        messages[newest]['content'] = visual_content(provider, visual[0])
    if provider == 'gpt' and config.get('connection_mode') == 'chatgpt_plan':
        from chatgpt_plan import invoke
        result = invoke('reply', model=config['chatgpt_model'], instruction=instruction, messages=messages, max_output_tokens=output_tokens,
                        **({'effort': effort} if effort else {}))
        context_budget.reported_usage(budget, result.get('usage'))
        return result['text'], []
    if provider == 'gpt':
        payload = {'model': config['llm_model'], 'instructions': instruction,
                   'input': messages, 'store': False, 'max_output_tokens': output_tokens}
        if config['web_search']:
            payload['tools'] = [{'type': 'web_search'}]
        if effort:
            payload['reasoning'] = {'effort': effort}
        result = post(provider, config, OPENAI + 'responses', payload)
        parts = [p for item in result.get('output', []) if item.get('type') == 'message'
                 for p in item.get('content', []) if p.get('type') == 'output_text']
    else:
        payload = {'model': config['llm_model'], 'system_instruction': instruction,
                   'input': [{'type': 'user_input' if m['role'] == 'user' else 'model_output',
                              'content': m['content'] if isinstance(m['content'], list)
                              else [{'type': 'text', 'text': m['content']}]} for m in messages],
                   'store': False, 'generation_config': {'max_output_tokens': output_tokens}}
        if config['web_search']:
            payload['tools'] = [{'type': 'google_search'}]
        if effort:
            payload['generation_config']['thinking_level'] = effort
        result = post(provider, config, GOOGLE, payload)
        parts = [p for p in model_parts(result) if p.get('type') == 'text']
    context_budget.reported_usage(budget, result.get('usage'))
    if result.get('status') != 'completed':
        raise ValueError('The online provider did not complete its response.')
    sources = sources_for(parts)
    text = cited_text(parts, sources, provider)
    if not text:
        raise ValueError('The online provider returned no reply text.')
    return text, sources


def speech(provider, config, text):
    if provider == 'gpt' and config.get('connection_mode') == 'chatgpt_plan':
        raise ValueError('ChatGPT plan connection uses local Mio speech only.')
    if provider == 'gpt':
        return post(provider, config, OPENAI + 'audio/speech',
                    {'model': config['tts_model'], 'voice': config['tts_voice'],
                     'input': text, 'response_format': 'wav'}, audio=True)
    result = post(provider, config, GOOGLE, {
        'model': config['tts_model'], 'input': text, 'store': False,
        'response_format': {'type': 'audio'},
        'generation_config': {'speech_config': [{'voice': config['tts_voice']}]}})
    parts = [p for p in model_parts(result) if p.get('type') == 'audio']
    if result.get('status') != 'completed' or not parts:
        raise ValueError('Gemini returned no complete speech audio.')
    # Unary Interactions TTS returns a complete WAV (not raw streaming PCM).
    buffers = [base64.b64decode(part['data'], validate=True) for part in parts]
    if any(not audio.startswith(b'RIFF') for audio in buffers):
        raise ValueError('Gemini speech must return WAV audio. Select a compatible TTS model.')
    if len(buffers) == 1:
        return buffers[0]
    output = io.BytesIO()
    with wave.open(output, 'wb') as writer:
        params = None
        for audio in buffers:
            with wave.open(io.BytesIO(audio), 'rb') as reader:
                shape = (reader.getnchannels(), reader.getsampwidth(), reader.getframerate())
                if params is None:
                    params = shape
                    writer.setnchannels(shape[0])
                    writer.setsampwidth(shape[1])
                    writer.setframerate(shape[2])
                elif shape != params:
                    raise ValueError('Gemini returned incompatible audio segments.')
                writer.writeframes(reader.readframes(reader.getnframes()))
    return output.getvalue()
