"""Shared, editable retrieval limits for the dedicated memory reranker."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
PATH = ROOT/'MemoryReranker/config.json'


def validate(value):
    for key in ('cpu_threads','batch_size','max_pair_tokens','candidate_pool','max_results','online_max_results','passage_tokens','profile_tokens','format_tokens'):
        if type(value.get(key)) is not int or value[key] < 1:
            raise ValueError(key+': positive integer required.')
    for key in ('min_score','timeout_seconds'):
        if type(value.get(key)) not in (int,float) or not __import__('math').isfinite(value[key]):
            raise ValueError(key+': finite number required.')
    if not 0 <= value['min_score'] <= 1 or value['timeout_seconds'] <= 0:
        raise ValueError('Relevance score must be between 0 and 1; timeout must be positive.')
    if value['device'] not in ('cpu','cuda:0'):
        raise ValueError('Choose cpu or cuda:0 with the configured GPU UUID.')
    if value['device']=='cuda:0' and not str(value.get('gpu_uuid','')).startswith('GPU-'):
        raise ValueError('A GPU UUID is required.')
    if value['max_pair_tokens'] > 512:
        raise ValueError('This reranker supports at most 512 tokens per query/passage pair.')
    if value['candidate_pool'] < max(value['max_results'], value['online_max_results']):
        raise ValueError('Candidate pool must cover the requested result count (LM Studio and online).')
    allocations = json.loads((ROOT/'MainApp/config/context_allocations.json').read_text(encoding='utf-8-sig'))
    # Each count must fit its own memory reserve: max_results with the smallest one, online_max_results with the full one.
    tuned = allocations['local']['reserves']
    for limit, key in ((tuned['identity_and_vector_memory'], 'max_results'),
                       (allocations['full_context']['identity_and_vector_memory'], 'online_max_results')):
        total = tuned['personal_information']+value['profile_tokens']+value['format_tokens']+value[key]*value['passage_tokens']
        if total > limit:
            raise ValueError(f'{key}: personal cards, profile, memories and formatting exceed the memory budget ({total} / {limit}).')
    for key in ('model_path','tokenizer_path'):
        path = (PATH.parent/value[key]).resolve()
        if not path.is_relative_to(PATH.parent.resolve()):
            raise ValueError('Model files must stay in the dedicated reranker folder.')
    return value


def load():
    """Validated limits; max_results follows the memory budget of the model in use."""
    from context_budget import local_profile
    value = validate(json.loads(PATH.read_text(encoding='utf-8-sig')))
    allocations = json.loads((ROOT/'MainApp/config/context_allocations.json').read_text(encoding='utf-8-sig'))
    return dict(value, max_results=memories_for(local_profile(allocations)['reserves']['identity_and_vector_memory'], value, allocations))


def memories_for(memory_tokens, value, allocations):
    """Number of memories for a memory budget: max_results at the tuned one, online_max_results at the full one."""
    low = allocations['local']['reserves']['identity_and_vector_memory']
    high = allocations['full_context']['identity_and_vector_memory']
    part = min(1.0, max(0.0, (memory_tokens - low) / (high - low)))
    return value['max_results'] + int(part * (value['online_max_results'] - value['max_results']))
