"""Persistent model in its own Python; no model loaded in Mio's interpreter."""
import atexit
import json
import logging
import queue
import subprocess
import threading
from reranker_config import load, ROOT
from service_python import service_python
_LOCK=threading.Lock()
_PROCESS=None
_READY=None
_SIGNATURE=None


def close():
    global _PROCESS
    process=_PROCESS
    _PROCESS=None
    if process is not None:
        try:process.stdin.close()
        except (OSError,ValueError):pass
        try:process.wait(timeout=3)
        except subprocess.TimeoutExpired:process.terminate()
atexit.register(close)


def _worker(config):
    global _PROCESS,_READY,_SIGNATURE
    signature=json.dumps(config,sort_keys=True)
    if _PROCESS is not None and _PROCESS.poll() is None and _SIGNATURE==signature:
        return
    close()
    directory=ROOT/'MemoryReranker'
    (directory/'logs').mkdir(exist_ok=True)
    with (directory/'logs/worker.log').open('a',encoding='utf-8') as errors:
        _PROCESS=subprocess.Popen([service_python(directory),'-B','-u',str(directory/'worker.py')],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=errors,text=True,encoding='utf-8',
            cwd=directory,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    _SIGNATURE=signature
    ready=queue.Queue();_READY=ready
    process=_PROCESS
    def receive():
        try:
            for line in process.stdout:
                ready.put(json.loads(line))
        except Exception as error:ready.put(dict(error=str(error)))
        finally:ready.put(dict(error='Memory reranker stopped.'))
    threading.Thread(target=receive,daemon=True,name='Mio-Reranker-Pipe').start()


def rank(query,passages):
    config=load()
    with _LOCK:
        _worker(config)
        _PROCESS.stdin.write(json.dumps(dict(query=query[:1800],texts=passages),ensure_ascii=False)+'\n')
        _PROCESS.stdin.flush()
        try:result=_READY.get(timeout=config['timeout_seconds'])
        except queue.Empty:
            close();raise TimeoutError('Memory reranker timed out; no substitute ranking used.')
        if result.get('error'):
            close();raise RuntimeError(result['error'])
        if len(result['scores'])!=len(passages):
            close();raise ValueError('Memory reranker returned incomplete scores.')
        logging.info('Memory reranker: %s passages evaluated on %s; %s.',len(passages),result.get('device'),result.get('gpu_uuid',''))
        return result['scores']
