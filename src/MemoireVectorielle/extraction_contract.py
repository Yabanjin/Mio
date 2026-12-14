"""Extraction contracts and bounded sizing; no model or network at import."""
import json
import re

def sizing(context, config):
    """Use the editor values exactly; context checks remain separate guards."""
    names = {'extraction_source_chars':'source_chars','extraction_max_tokens':'output_tokens',
             'max_new_facts_per_turn':'max_facts','extraction_batch_size':'batch_size','extraction_context_exchanges':'context_exchanges'}
    values = {}
    for key, target in names.items():
        value = config[key]
        if type(value) is not int or value < 1:
            raise ValueError((str(key) + ': positive whole number required'))
        values[target] = value
    if values['output_tokens'] > 900:
        raise ValueError('Extraction reply: 900 tokens at most; lower extraction_max_tokens')
    if values['source_chars'] < 12:
        raise ValueError('extraction_source_chars must allow a quotation of 12 characters')
    values['context'] = int(context)
    return values


def schema(subjects, maximum, fact_chars=400):
    quote = {'type':'object','properties':{
        'text':{'type':'string','minLength':12,'maxLength':fact_chars},
        'subject':{'type':'string','enum':list(subjects)},
        'entity':{'type':'string'},
        'entity_basis':{'type':'string','enum':['explicit_name','model_addressee','user_statement','ambiguous']},
        'property':{'type':'string','enum':['birth_date','name','hair_color','eye_color','relationship','preference','identity','operation','other']},
        'durable':{'type':'boolean'}},
        'required':['text','subject','entity','entity_basis','property','durable'],'additionalProperties':False}
    return {'type':'object','properties':{'sources':{'type':'array','items':{'type':'object','properties':{
        'source_id':{'type':'string'},'quotes':{'type':'array','maxItems':maximum,'items':quote}},
        'required':['source_id','quotes'],'additionalProperties':False}}},'required':['sources'],'additionalProperties':False}

def read(content):
    content = content.strip()
    if content.startswith('```'):
        content = re.sub(r'^```(?:json)?\s*|\s*```$', '', content, flags=re.I).strip()
    value = json.loads(content)
    if not isinstance(value,dict) or not isinstance(value.get('sources'),list):
        raise ValueError('Extraction: sources must be a JSON array')
    return value['sources']

def validate(rows, jobs, subjects, maximum, fact_chars=400):
    expected = {job['id']:job for job in jobs}
    if len(rows) != len(expected):
        raise ValueError('Extraction: one result required for each source')
    seen = set()
    for row in rows:
        if not isinstance(row,dict) or row.get('source_id') not in expected or row['source_id'] in seen:
            raise ValueError('Extraction: invalid, duplicate or invented source ID')
        seen.add(row['source_id'])
        quotes = row.get('quotes')
        if not isinstance(quotes,list) or len(quotes)>maximum:
            raise ValueError('Extraction: invalid fact list or output limit exceeded')
        source = ' '.join(expected[row['source_id']]['text'].split()).casefold()
        for q in quotes:
            if not isinstance(q,dict):raise ValueError('Extraction: invalid fact')
            if not all(isinstance(q.get(k),str) for k in ('text','subject','entity','entity_basis','property')) or type(q.get('durable')) is not bool:
                raise ValueError('Extraction: missing or invalid fact fields')
            text = ' '.join(q['text'].split())
            if not 12<=len(text)<=fact_chars or text.casefold() not in source:
                raise ValueError('Extraction: quotation absent from its source or invalid length')
            if q['subject'] not in subjects or q['entity_basis'] not in {'explicit_name','model_addressee','user_statement','ambiguous'}:
                raise ValueError('Extraction: invalid category or attribution basis')
            if q['property'] not in {'birth_date','name','hair_color','eye_color','relationship','preference','identity','operation','other'}:
                raise ValueError('Extraction: invalid property')
    return rows
