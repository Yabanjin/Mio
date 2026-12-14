"""Validation of the editable memory settings; no services or ML imports."""
from urllib.parse import urlsplit
import math

def positive(value, key, minimum=1):
    if type(value.get(key)) is not int or value[key] < minimum:
        raise ValueError((str(key) + ': whole number, ' + str(minimum) + ' or more'))

def validate_client(value):
    threshold = value['memory_min_stt_confidence']
    if type(threshold) not in (int,float) or not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError('memory_min_stt_confidence: number from 0 to 1')
    positive(value,'extraction_context_exchanges')
    for key in ('query_chars','max_prompt_chars','profile_budget_chars','recall_budget_chars','max_new_facts_per_turn','extraction_batch_size','extraction_source_chars','extraction_max_tokens'):
        positive(value,key,12 if key=='extraction_source_chars' else 16 if key=='query_chars' else 1)
    for key in ('search_timeout_seconds','extraction_batch_spacing_seconds','extraction_retry_seconds'):
        v=value[key]
        if type(v) not in (int,float) or not math.isfinite(v) or v < (0 if key.endswith('spacing_seconds') else 0.001):
            raise ValueError((str(key) + ': valid duration required'))
    if value['profile_budget_chars']+value['recall_budget_chars']>value['max_prompt_chars']:
        raise ValueError('The profile and recall sizes exceed the total memory size')
    if value['extraction_max_tokens']>900:
        raise ValueError('Extraction reply: 900 tokens at most')
    url=urlsplit(value['url'])
    if url.scheme not in ('http','https') or not url.hostname or url.username or url.password:
        raise ValueError('Memory service: HTTP(S) address without user name or password required')
    for key in ('enabled','local_memory_enabled','gpt_memory_enabled','gemini_memory_enabled'):
        if key in value and type(value[key]) is not bool:raise ValueError((str(key) + ': on or off required'))

def validate_server(value):
    for key in ('port','max_results','max_fact_chars','first_active_id','embedding_cache_size','cpu_threads'):
        positive(value,key,12 if key=='max_fact_chars' else 1)
    if value['port']>65535:raise ValueError('Invalid memory port')
    if value['max_fact_chars']>400:raise ValueError('A memory is limited to 400 characters')
    v=value['min_similarity']
    if type(v) not in (int,float) or not math.isfinite(v) or not -1<=v<=1:raise ValueError('Similarity: from -1 to 1')
    if value['device']!='cpu' and not (value['device'].startswith('cuda:') and value['device'][5:].isdigit()):
        raise ValueError('Device: cpu or cuda:N (number among the visible graphics cards)')
    if not str(value['host']).strip() or not str(value['model']).strip():raise ValueError('Address and model required')
