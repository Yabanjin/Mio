"""Thin memory editor client; browsing never starts a model or a service."""
from pathlib import Path
import importlib.util
import json
from urllib import request, error
from urllib.parse import urlsplit

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('The memory service refused the redirection.')

class MemoryClient:
    def __init__(self, root):
        self.root = Path(root)
        self.memory_root = self.root / 'MemoireVectorielle'
        self.fact_limit = int(json.loads((self.memory_root / 'config.json').read_text(encoding='utf-8-sig'))['max_fact_chars'])
        spec = importlib.util.spec_from_file_location('mio_memory_management_ui', self.memory_root / 'memory_management.py')
        self.store = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.store)
        self.opener = request.build_opener(request.ProxyHandler({}), NoRedirect())

    def list(self, namespace, query, state, offset):
        return self.store.browse(self.memory_root, namespace, query, state, offset)

    def detail(self, namespace, memory_id):
        return self.store.detail(self.memory_root, namespace, memory_id)

    def usage(self, namespace):
        def load(relative):
            return json.loads((self.root / relative).read_text(encoding='utf-8-sig'))
        flags = load('settings/modules.json')
        memory = load('MainApp/config/memoire_vectorielle.json')
        global_on = bool(flags.get('vector_memory') and memory.get('enabled'))
        if namespace == 'shared':
            bridge = load('settings/online/mio_gemini_bridge.json')
            active = global_on and memory.get('local_memory_enabled', True) and memory.get('gemini_memory_enabled', False) and bridge.get('enabled') and bridge.get('remember_exchanges')
        else:
            active = global_on and memory.get(('local' if namespace == 'local' else namespace) + '_memory_enabled', namespace == 'local')
        providers = {p: load('settings/online/' + p + '.json').get('enabled', False) for p in ('gpt','gemini')}
        if namespace == 'shared':
            active = active and flags.get('local_llm_enabled', True) and providers['gemini']
        elif namespace == 'local':
            active = active and flags.get('local_llm_enabled', True)
        else:
            active = active and providers[namespace]
        return bool(active)

    def mutate(self, namespace, payload):
        if namespace == 'shared':
            return self.store.mutate_shared(self.memory_root, payload)
        config = json.loads((self.root / 'MainApp/config/memoire_vectorielle.json').read_text(encoding='utf-8-sig'))
        url = config['url'].rstrip('/')
        parsed = urlsplit(url)
        if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1') or parsed.username or parsed.password:
            raise ValueError('Correcting search data needs the memory service of this installation.')
        try:
            with self.opener.open(url + '/health', timeout=3) as response:
                health = json.load(response)
            expected = self.store.instance_id(self.memory_root)
            if health.get('memory_instance') != expected or health.get('management_protocol') != 1:
                raise ValueError('Restart Mio completely to load the memory editor. Reload alone does not restart the memory service.')
            body = json.dumps(dict(payload, namespace=namespace, memory_instance=expected), ensure_ascii=False).encode('utf-8')
            call = request.Request(url + '/manage', body, {'Content-Type': 'application/json'}, method='POST')
            with self.opener.open(call, timeout=45) as response:
                result = json.load(response)
            if result.get('namespace') != namespace:
                raise ValueError('The answer belongs to another memory: refresh before continuing.')
            return result
        except error.HTTPError as exc:
            try:
                message = json.loads(exc.read(8192)).get('error', 'The change was refused.')
            except (ValueError, UnicodeError):
                message = 'The change was refused.'
            raise ValueError(message) from None
        except (error.URLError, TimeoutError, OSError):
            raise ValueError('The memory service does not answer or was interrupted. Your text stays in the entry. Refresh to check whether the change was saved before trying again.') from None
