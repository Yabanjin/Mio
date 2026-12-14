"""Fixed context allocations and final accounting; stored transcripts stay intact."""
import hashlib
import json
import math
import os
from pathlib import Path
import logging
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parent.parent
LOCK = threading.Lock()
ONLINE_CAP = 32000
# Documented capacities, not the application's lower operating ceiling.
CAPACITIES = {
    'gpt-6-luna': 1050000,
    'gemini-3.1-flash-lite': 1048576,
}

class ContextLimitExceeded(ValueError):
    pass

def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return {} if default is None else default

def estimate(text):
    # Explicitly approximate: UTF-8 accounts for Japanese better than chars/4.
    return math.ceil(len(str(text).encode('utf-8')) / 2)

def limits(provider, model, config=None):
    config = config or {}
    if provider == 'local':
        local = read_json(ROOT / 'settings/components/llm.json')
        return active_context(local), None
    catalog = read_json(ROOT / 'logs/context-model-limits.json')
    capacity = catalog.get(provider + ':' + model, {}).get('capacity') or CAPACITIES.get(model)
    return min(ONLINE_CAP, capacity) if capacity else ONLINE_CAP, capacity

def prompt_allocation(provider, model, actual_limit=None):
    """Fixed allocation shared by editors and request section checks."""
    allocations = read_json(ROOT / 'MainApp/config/context_allocations.json')
    profile = local_profile(allocations) if provider == 'local' else allocations['online']
    limit, _ = limits(provider, model)
    if actual_limit is not None:
        limit = min(limit, int(actual_limit))
    reserves = dict(profile['reserves'])
    # GPT and Gemini each have their own chat history size (Settings > Mio's memory), within the online cap.
    if provider in profile.get('history_tokens', {}):
        reserves['conversation_history'] = int(profile['history_tokens'][provider])
    reserved = sum(reserves.values())
    prompt_max = max(0, limit - reserved)
    fits = reserved <= limit
    if provider == 'local':
        # Memory/history are selectable ceilings, not simultaneous fixed reservations.
        reserved -= reserves['identity_and_vector_memory'] + reserves['conversation_history'] + reserves.get('personal_information', 0)
        reserved += profile['image_budget'] + profile['image_final_margin']
        prompt_max = profile['prompt_max_tokens']
        fits = reserved + prompt_max <= limit
    return {'limit': limit, 'reserves': reserves, 'reserved': reserved,
            'prompt_max_tokens': prompt_max,
            'allocation_fits': fits,
            'enforcement': allocations['enforcement']}


def cache_capacity(provider, model, capacity):
    if type(capacity) is not int or capacity <= 0:
        return
    with LOCK:
        path = ROOT / 'logs/context-model-limits.json'
        data = read_json(path)
        data[provider + ':' + model] = {'capacity': capacity, 'updated': time.time()}
        atomic_json(path, data)

def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)

def publish(stats):
    try:
        atomic_json(ROOT / 'logs' / ('context-budget-' + stats['provider'] + '-' + stats['purpose'] + '.json'), stats)
    except OSError:
        pass
    try:
        import chat_events
        chat_events.emit('context_budget', budget=stats)
    except ImportError:
        pass

def active_context(config):
    """Context size of Mio's engine in use; LM Studio and online engines each keep theirs."""
    if config.get('engine', 'lmstudio') != 'lmstudio':
        return min(ONLINE_CAP, int(config.get('online_context_length', ONLINE_CAP)))
    return min(ONLINE_CAP, int(config.get('context_length', 8192)))


def predefined_context(engine, allocations=None):
    """Context size given to a model the first time it is chosen."""
    allocations = allocations or read_json(ROOT / 'MainApp/config/context_allocations.json')
    return int(allocations['local']['reference_context'] if engine == 'lmstudio' else allocations['full_context']['context'])


def room_for_chat_and_memories(context, allocations):
    """Tokens left once the fixed parts (prompt, rules, outfits, images, message, reply) are counted."""
    profile = allocations['local']
    fixed = sum(value for key, value in profile['reserves'].items()
                if key not in ('identity_and_vector_memory', 'conversation_history', 'personal_information'))
    return context - fixed - profile['prompt_max_tokens'] - profile['image_budget'] - profile['image_final_margin']


def predefined_budgets(context, allocations=None):
    """Chat history and memories for a context size: the tuned values at 17384, the full ones at 32000,
    in proportion in between. Below 17384 the two share the remaining room, as they always did."""
    allocations = allocations or read_json(ROOT / 'MainApp/config/context_allocations.json')
    low, high = allocations['local'], allocations['full_context']
    start, end = low['reference_context'], high['context']
    part = min(1.0, max(0.0, (context - start) / (end - start)))
    return {name: int(low['reserves'][key] + part * (high[key] - low['reserves'][key]))
            for name, key in (('history', 'conversation_history'), ('memory', 'identity_and_vector_memory'))}


def budget_key(engine, model):
    return engine + ':' + model


def model_budgets(config, allocations=None):
    """Context, chat history and memories of the model in use: the user's own values for this model
    (llm.json, model_budgets), else the predefined ones."""
    context = active_context(config)
    saved = (config.get('model_budgets') or {}).get(budget_key(config.get('engine', 'lmstudio'), config.get('model', ''))) or {}
    predefined = predefined_budgets(context, allocations)
    return {'context': context, 'history': int(saved.get('history', predefined['history'])),
            'memory': int(saved.get('memory', predefined['memory']))}


def budgets_for(config, engine, model, allocations=None):
    """What the model page shows when a model is chosen: its saved values, else the predefined ones."""
    saved = (config.get('model_budgets') or {}).get(budget_key(engine, model)) or {}
    if not saved and engine == config.get('engine', 'lmstudio') and model == config.get('model', ''):
        context = active_context(config)  # in use, never changed on this page
    else:
        context = min(ONLINE_CAP, int(saved.get('context', predefined_context(engine, allocations))))
    return {'context': context, **predefined_budgets(context, allocations),
            **{name: int(saved[name]) for name in ('history', 'memory') if name in saved}}


def budget_limits(context, allocations=None):
    """(lowest, highest) chat history and memories allowed for this context size."""
    allocations = allocations or read_json(ROOT / 'MainApp/config/context_allocations.json')
    low, high = allocations['local']['reserves'], allocations['full_context']
    memory = (low['identity_and_vector_memory'], high['identity_and_vector_memory'])
    room = room_for_chat_and_memories(context, allocations)
    return {'history': (0, max(low['conversation_history'], room - memory[0])), 'memory': memory, 'room': room}


def check_budgets(context, history, memory, allocations=None):
    """Clear refusal of values that do not fit together."""
    allocations = allocations or read_json(ROOT / 'MainApp/config/context_allocations.json')
    limits_ = budget_limits(context, allocations)
    for name, label in (('history', 'Recent chat'), ('memory', 'Memories')):
        value, (lowest, highest) = {'history': history, 'memory': memory}[name], limits_[name]
        if type(value) is not int or not lowest <= value <= highest:
            raise ValueError(f'{label}: whole number, {lowest} – {highest} tokens for this context size.')
    tuned = allocations['local']['reserves']
    if history + memory > max(limits_['room'], tuned['conversation_history'] + tuned['identity_and_vector_memory']):
        raise ValueError(f'Recent chat and memories together: {limits_["room"]} tokens at most for this context size.')


def with_budgets(config, engine, model, context, history, memory, allocations=None):
    """Copy of llm.json with these values for this model. Only values the user changed are stored,
    so an untouched model always follows the predefined ones."""
    result = dict(config)
    table = {key: dict(value) for key, value in (config.get('model_budgets') or {}).items()}
    old = config.get('engine', 'lmstudio'), config.get('model', '')
    if old != (engine, model) and budget_key(*old) not in table and active_context(config) != predefined_context(old[0], allocations):
        table[budget_key(*old)] = {'context': active_context(config)}  # size set before this page kept one per model
    predefined = predefined_budgets(context, allocations)
    own = {name: value for name, value in (('history', history), ('memory', memory)) if value != predefined[name]}
    if own or context != predefined_context(engine, allocations):
        own['context'] = context
    key = budget_key(engine, model)
    if own:
        table[key] = own
    else:
        table.pop(key, None)
    unchanged = (engine, model) == old and key not in (config.get('model_budgets') or {}) and set(own) <= {'context'} and context == active_context(config)
    if unchanged:
        table.pop(key, None)  # nothing changed on the page: nothing to write
    if table or 'model_budgets' in config:
        result['model_budgets'] = table
    result['context_length' if engine == 'lmstudio' else 'online_context_length'] = context
    return result


def local_profile(allocations=None):
    """Mio's allocation, with the chat history and memories of the model in use."""
    allocations = allocations or read_json(ROOT / 'MainApp/config/context_allocations.json')
    budgets = model_budgets(read_json(ROOT / 'settings/components/llm.json'), allocations)
    profile = dict(allocations['local'])
    profile['reserves'] = dict(profile['reserves'], conversation_history=budgets['history'], identity_and_vector_memory=budgets['memory'])
    return profile


def accounting(stats):
    # remaining is physically unused capacity; text_remaining excludes protected space.
    images = stats.get('image_tokens', 0)
    image_budget = stats.get('image_budget', 0)
    margin = stats.get('image_final_margin', 0)
    stats['remaining'] = stats['limit'] - stats['reserve'] - stats['input_tokens']
    stats['text_limit'] = stats['limit'] - stats['reserve'] - image_budget - margin
    stats['text_tokens'] = max(0, stats['input_tokens'] - images)
    stats['image_unused'] = max(0, image_budget - images)
    stats['text_remaining'] = stats['remaining'] - stats['image_unused'] - margin
    stats['status'] = 'blocked' if stats['text_remaining'] < 0 or (image_budget and images > image_budget) else 'ready'
    return stats


def conversation_budget_help():
    p = local_profile()
    return (f"Images: an envelope of {p['image_budget']} tokens, never lent to the text, even without an image. "
            f"Final margin: {p['image_final_margin']} tokens; reply reserved: {p['reserves']['output']}. "
            f"Attitudes: an envelope of {p.get('attitude_budget', 0)} tokens, not lent to memories or history. "
            f"Personal information: {p['reserves'].get('personal_information', 0)} tokens inside the memory block, outside history. "
            "Shared between 1 to 3 images of the current message, overview and 896-pixel details as room allows.\n"
            f"History: text only, at most {p['reserves']['conversation_history']} tokens. Memories and history share "
            "the remaining text budget; the oldest complete exchanges leave first. "
            "The memory and history caps are not reserves to add up.")


def describe(stats):
    prefix = '' if stats.get('exact') else '≈ '
    return (f"{stats['model']}: {prefix}{stats['input_tokens']:,} + {stats['reserve']:,} reply / "
            f"{stats['limit']:,} tokens; {stats['remaining']:,} left").replace(',', ' ')

def check(provider, model, messages, reserve, *, exact_count=None, actual_limit=None,
          purpose='conversation', tools=None, image_tokens=0, picture_instruction=''):
    limit, capacity = limits(provider, model)
    if actual_limit:
        limit = min(limit, actual_limit)
    system = '\n\n'.join(str(m.get('content', '')) for m in messages if m.get('role') == 'system')
    turns = [m for m in messages if m.get('role') != 'system']
    history = turns[:-1]
    newest = turns[-1:] if turns else []
    text = '\n'.join(str(m.get('content', '')) for m in messages)
    overhead = 12 * len(messages) + 32
    tool_text = json.dumps(tools, ensure_ascii=False) if tools else ''
    allocation = prompt_allocation(provider, model, actual_limit)
    if picture_instruction:  # room for Mio's notes of the pictures, on top of the usual reply
        from chat_images import NOTE_RESERVE
        allocation['reserves']['output'] += NOTE_RESERVE
    if purpose == 'extraction':
        internal = (ROOT / 'MemoireVectorielle/internal/avatar_extraction.txt').read_text(encoding='utf-8-sig').strip()
        prompt = system.replace(internal, '', 1).strip()
        output_limit = 900 if provider == 'local' else 2048
        prompt_limit = max(0, limit - 3072 - 512 - 256 - output_limit)
        for label, used, maximum in (
            ('Extraction instruction', estimate(prompt), prompt_limit),
            ('Internal extraction rule', estimate(internal), 512),
            ('Extraction sources', estimate('\n'.join(str(m.get('content', '')) for m in turns)), max(0,limit-estimate(system)-reserve-256)),
            ('Extraction reply', reserve, output_limit),
            ('Extraction layout', overhead + estimate(tool_text), 256)):
            if used > maximum:
                raise ContextLimitExceeded((str(label) + ': about ' + str(used) + ' / ' + str(maximum) + ' tokens. Nothing was sent.'))
    if purpose == 'conversation':
        budgets = allocation['reserves']
        archived_history_cost = 0
        system_for_budget = system
        if provider == 'local':
            from context_sections import HISTORY_FORMAT
            marker = HISTORY_FORMAT + '\n<chat_history>\n'
            start = system.find(marker)
            if start >= 0:
                end = system.find('</chat_history>', start + len(marker))
                if end >= 0:
                    end += len('</chat_history>')
                    archive = system[start:end]
                    archived_history_cost = estimate(archive) + 12
                    system_for_budget = system[:start] + system[end:]
        message_cost = sum(estimate(m.get('content', '')) for m in newest)
        if picture_instruction and any(picture_instruction in m.get('content', '') for m in newest):
            message_cost -= estimate(picture_instruction)  # counted with the rules, not with the user's message
            system_for_budget += picture_instruction
        for label, used, maximum in (
            ('Reply', reserve, budgets['output']),
            ('Your message (text)', message_cost, budgets['current_user_message']),
            ('Chat history', archived_history_cost + sum(estimate(m.get('content', '')) + 12 for m in history), budgets['conversation_history']),
            ('Layout and tools', overhead - (12 * len(history) if provider == 'local' else 0) + estimate(tool_text), budgets['template_and_safety_margin']),
            ('All rules together', estimate(system_for_budget), allocation['prompt_max_tokens'] + sum(budgets.get(k, 0) for k in ('internal_instructions_and_actions', 'avatars', 'identity_and_vector_memory', 'shared_context_and_consultation_results', 'commands')))):
            if used > maximum:
                raise ContextLimitExceeded((str(label) + ': about ' + str(used) + ' / ' + str(maximum) + ' tokens allowed. Nothing was sent.'))
    count = (exact_count if type(exact_count) is int and exact_count >= 0 else estimate(text + tool_text) + overhead) + image_tokens
    reply_reserve = allocation['reserves']['output'] if provider == 'local' and purpose == 'conversation' else reserve
    stats = {'provider': provider, 'model': model, 'purpose': purpose, 'timestamp': time.time(),
             'input_tokens': count, 'exact': exact_count is not None and not image_tokens, 'image_tokens': image_tokens, 'reserve': reply_reserve, 'requested_output_tokens': reserve,
             'limit': limit, 'capacity': capacity, 'remaining': limit - reply_reserve - count,
             'characters': len(text), 'messages': len(messages),
             'system_estimate': estimate(system),
             'history_estimate': sum(estimate(m.get('content', '')) for m in history),
             'message_estimate': sum(estimate(m.get('content', '')) for m in newest),
             'tools_estimate': estimate(tool_text),
             'request_hash': hashlib.sha256(text.encode()).hexdigest()}
    stats['prompt_max_tokens'] = allocation['prompt_max_tokens']
    final_margin = int(read_json(ROOT / 'MainApp/config/context_allocations.json')['local']['image_final_margin']) if provider == 'local' and purpose == 'conversation' else 0
    stats['image_final_margin'] = final_margin
    image_budget = int(read_json(ROOT / 'MainApp/config/context_allocations.json')['local']['image_budget']) if provider == 'local' and purpose == 'conversation' else 0
    if image_budget and image_tokens > image_budget:
        raise ContextLimitExceeded(('Images: ' + str(image_tokens) + ' / ' + str(image_budget) + ' tokens allowed.'))
    stats['image_budget'] = image_budget
    accounting(stats)
    publish(stats)
    if stats['status'] == 'blocked':
        raise ContextLimitExceeded(('The message is too long: ' + str(describe(stats)) + '. Kept for images: ' + str(image_budget) + ', final margin: ' + str(final_margin) + '. Nothing was sent.'))
    return stats

def local_check(payload, purpose='conversation', image_tokens=0, picture_instruction=''):
    config = read_json(ROOT / 'settings/components/llm.json')
    counted = {}
    if config.get('engine') == 'lmstudio':
        try:
            from count_local_context import count
            counted = count({'url': config['url'], 'model': payload['model'], 'messages': payload['messages']})
        except Exception as error:
            logging.warning('Exact count unavailable (%s), estimate kept.', type(error).__name__)
    return check('local', payload['model'], payload['messages'], int(payload.get('max_tokens', 500)),
                 exact_count=counted.get('tokens'), actual_limit=counted.get('context'), purpose=purpose, image_tokens=image_tokens,
                 picture_instruction=picture_instruction)

def reported_usage(stats, usage):
    if not isinstance(usage, dict):
        return
    count = usage.get('input_tokens', usage.get('prompt_tokens', usage.get('total_input_tokens')))
    if type(count) is int and count >= 0:
        stats = dict(stats, input_tokens=count, exact=True, measured_after=True,
                     remaining=stats['limit'] - stats['reserve'] - count)
        accounting(stats)
        publish(stats)

def online_check(provider, config, instruction, messages, tools=None, purpose='conversation', image_tokens=0):
    """Count with provider APIs when available; otherwise explicitly estimate."""
    import requests
    from online_services import credential
    model = config.get('chatgpt_model') if config.get('connection_mode') == 'chatgpt_plan' else config['llm_model']
    count = None
    try:
        if provider == 'gpt' and config.get('connection_mode') == 'chatgpt_plan':
            from chatgpt_plan import invoke
            result = invoke('count', model=model, instruction=instruction, messages=messages)
            count = result.get('input_tokens')
        elif provider == 'gpt':
            body = {'model': model, 'instructions': instruction, 'input': messages}
            if tools:
                body['tools'] = tools
            with requests.post('https://api.openai.com/v1/responses/input_tokens', json=body,
                               headers={'Authorization': 'Bearer ' + credential(provider, config)},
                               timeout=(3, 8), allow_redirects=False) as response:
                if response.status_code == 200:
                    count = response.json().get('input_tokens')
        else:
            from urllib.parse import quote
            headers = {'x-goog-api-key': credential(provider, config)}
            base = 'https://generativelanguage.googleapis.com/v1beta/models/' + quote(model, safe='')
            # Metadata has no prompt content. Cache once per process/model.
            if not hasattr(online_check, 'seen'):
                online_check.seen = set()
            if model not in online_check.seen:
                with requests.get(base, headers=headers, timeout=(3, 5), allow_redirects=False) as response:
                    if response.status_code == 200:
                        cache_capacity(provider, model, response.json().get('inputTokenLimit'))
                online_check.seen.add(model)
            # Interactions uses a different envelope. Its check below uses the
            # estimate; do not send a countTokens request whose result is discarded.
    except (OSError, ValueError, requests.RequestException):
        pass
    stats = check(provider, model, [{'role': 'system', 'content': instruction}, *messages], config.get('_extraction_max_tokens', 2048) if purpose == 'extraction' else 2048,
                  exact_count=count if provider == 'gpt' else None, purpose=purpose, tools=tools, image_tokens=image_tokens)
    return stats
