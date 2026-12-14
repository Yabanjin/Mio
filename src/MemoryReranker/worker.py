"""Dedicated GPU reranker. One JSON request/response per line, local stdin/stdout only."""
import json
import math
import os
import sys
from pathlib import Path
os.environ['TOKENIZERS_PARALLELISM'] = 'false'
ROOT = Path(__file__).resolve().parent
CONFIG = json.loads((ROOT/'config.json').read_text(encoding='utf-8-sig'))
if CONFIG['device'].startswith('cuda:'):
    # No card chosen: the system decides (an empty value would hide every card).
    if CONFIG['gpu_uuid']:
        os.environ['CUDA_VISIBLE_DEVICES'] = CONFIG['gpu_uuid']
import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer
options = ort.SessionOptions()
options.intra_op_num_threads = CONFIG['cpu_threads']
options.inter_op_num_threads = 1
if CONFIG['device'].startswith('cuda:'):
    ort.preload_dlls()  # the CUDA libraries shipped with PyTorch
    providers = [('CUDAExecutionProvider', {'device_id':0, 'arena_extend_strategy':'kSameAsRequested'})]
else:
    providers = ['CPUExecutionProvider']
SESSION = ort.InferenceSession(str(ROOT/CONFIG['model_path']),sess_options=options,providers=providers)
if CONFIG['device'].startswith('cuda:') and 'CUDAExecutionProvider' not in SESSION.get_providers():
    raise RuntimeError('GPU reranker requested but CUDA could not initialize.')
TOKENIZER = Tokenizer.from_file(str(ROOT/CONFIG['tokenizer_path']))
TOKENIZER.enable_truncation(max_length=CONFIG['max_pair_tokens'])
TOKENIZER.enable_padding(pad_id=1,pad_token='<pad>')
INPUTS = {item.name for item in SESSION.get_inputs()}


def rank(query, texts):
    if not isinstance(query,str) or not query.strip() or len(query)>1800:
        raise ValueError('Nonempty query of at most 1800 characters required.')
    if not isinstance(texts,list) or any(not isinstance(text,str) for text in texts):
        raise ValueError('A list of passage strings is required.')
    scores = []
    for start in range(0,len(texts),CONFIG['batch_size']):
        encodings = TOKENIZER.encode_batch([(query,text) for text in texts[start:start+CONFIG['batch_size']]])
        inputs = {'input_ids':np.array([item.ids for item in encodings],dtype=np.int64),
                  'attention_mask':np.array([item.attention_mask for item in encodings],dtype=np.int64),
                  'token_type_ids':np.array([item.type_ids for item in encodings],dtype=np.int64)}
        logits = SESSION.run(None,{key:value for key,value in inputs.items() if key in INPUTS})[0].reshape(-1)
        scores.extend(float(1/(1+math.exp(-max(-60,min(60,float(logit)))))) for logit in logits)
    return scores


if __name__ == '__main__':
    # The pipe closes when Mio exits, releasing model memory without a resident service.
    for line in sys.stdin:
        try:
            request = json.loads(line)
            result = dict(scores=rank(request['query'],request['texts']),model=CONFIG['model'],device=CONFIG['device'],providers=SESSION.get_providers(),gpu_uuid=CONFIG.get('gpu_uuid'))
        except Exception as error:
            result = dict(error=str(error))
        print(json.dumps(result,ensure_ascii=False),flush=True)
