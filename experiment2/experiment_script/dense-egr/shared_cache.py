"""Dataset-local, ID-bound shared caches. Short write lock never encloses inference."""
import hashlib
import json
import os
import threading
from pathlib import Path
from common import OUTPUT, atomic


class SharedRows:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.rows = [json.loads(line) for line in self.path.read_text().splitlines() if line.strip()]
        self.by_id = {row['id']: row for row in self.rows}
        if len(self.by_id) != len(self.rows):
            raise ValueError('Duplicate source IDs')
        self.original = self.invariant()

    def invariant(self):
        return hashlib.sha256(json.dumps([{k:v for k,v in r.items() if k not in
            ('decomposed_questions','decomposition_metadata','native_top20_cache','egr_cache_events')}
            for r in self.rows], ensure_ascii=False, sort_keys=True).encode()).hexdigest()

    def update(self, qid, **fields):
        from filelock import FileLock
        with self.lock, FileLock(str(self.path) + '.cache.lock'):
            # Re-read to preserve updates from any prior owner, never stale snapshots.
            rows = [json.loads(line) for line in self.path.read_text().splitlines() if line.strip()]
            by_id = {row['id']: row for row in rows}
            if by_id[qid]['question'] != self.by_id[qid]['question']:
                raise ValueError('Question changed during cache update')
            by_id[qid].update(fields)
            self.rows, self.by_id = rows, by_id
            if self.invariant() != self.original:
                raise ValueError('Non-cache input changed during execution')
            temp = self.path.with_suffix('.cache.tmp')
            temp.write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows),encoding='utf-8')
            os.replace(temp,self.path)


class LazyPlans(dict):
    """get() is called by run_chain ONLY after the actual EGR gate routes."""
    def __init__(self, cfg, output):
        import yaml
        from dotenv import load_dotenv
        self.store = SharedRows(cfg['native_cache_source'])
        self.local = threading.local()
        self.output = Path(output)
        config_path = Path(cfg['common_config'])
        load_dotenv(config_path.parent / '.env', override=False)
        self.model = yaml.safe_load(config_path.read_text())['model']['ds_llm']
        from decomposition_prompt import decomposition_messages, PROMPT_VERSION
        self.messages = decomposition_messages
        self.version = PROMPT_VERSION
        self.prompt_hash = hashlib.sha256(Path(__file__).with_name('decomposition_prompt.py').read_bytes()).hexdigest()
        self.events = {}
        self.event_lock = threading.RLock()
        self.client = None
        self.client_lock = threading.Lock()

    def bind_id(self, qid):
        self.local.id = qid
        self.local.events = {'egr_plan_requested':False,'decomposition_cache_hit':False,'decomposition_api_calls':0}

    def get(self, question, default=None):
        qid = self.local.id
        row = self.store.by_id[qid]
        if row['question'] != question:
            raise ValueError('ID-bound question mismatch')
        self.local.events['egr_plan_requested'] = True
        metadata = row.get('decomposition_metadata') or {}
        plan = row.get('decomposed_questions')
        if self.valid(plan) and metadata.get('prompt_sha256') == self.prompt_hash and metadata.get('model') == self.model['chat_model']:
            self.local.events['decomposition_cache_hit'] = True
            return plan
        key = hashlib.sha256(str(qid).encode()).hexdigest()
        cache = OUTPUT / 'shared-decomposition' / self.store.path.stem / key
        messages = self.messages(question)  # exact operator-specified template; no contexts/Gold
        for path in sorted(cache.glob('attempt-*.json')):
            old = json.loads(path.read_text())
            if old.get('question') != question or old.get('prompt_sha256') != self.prompt_hash:
                raise ValueError('Incompatible decomposition request checkpoint')
            if old.get('plan'):
                self.save(qid,old['plan'],old)
                self.local.events['decomposition_cache_hit'] = True
                return old['plan']
        attempts = list(cache.glob('attempt-*.json'))
        limit = 2
        approval = OUTPUT / 'shared-decomposition' / 'retry-approval.json'
        if approval.exists():
            authorized = json.loads(approval.read_text())
            if authorized.get('approved') is True and self.store.path.stem == 'musique' and qid in authorized.get('ids',[]):
                limit = 2 + int(authorized['additional_attempts_per_id'])
        if len(attempts) >= limit:
            raise RuntimeError(f'Decomposition per-ID request budget exhausted: {qid}')
        with self.client_lock:
            if self.client is None:
                from openai import OpenAI
                api_key = self.model['api_key']
                if api_key.startswith('${'):
                    api_key = os.environ.get(api_key[2:-1])
                if not api_key:
                    raise ValueError('Missing decomposition API key')
                self.client = OpenAI(base_url=self.model['api_base'],api_key=api_key,
                    max_retries=0,timeout=self.model.get('timeout',6000))
        last = None
        for attempt in range(len(attempts),limit):
            path = cache / f'attempt-{attempt}.json'
            entry = {'id':qid,'question':question,'prompt_sha256':self.prompt_hash,
                     'model':self.model['chat_model'],'messages':messages,'status':'started'}
            atomic(path,entry)  # reserve attempt before network; crashes cannot exceed budget
            self.local.events['decomposition_api_calls'] += 1
            try:
                response = self.client.chat.completions.create(model=self.model['chat_model'],messages=messages,
                    temperature=self.model.get('temperature',0),max_tokens=self.model.get('max_tokens',10000),
                    extra_body=self.model.get('extra_body',{}))
                raw = response.choices[0].message.content or ''
                usage = response.usage.model_dump() if response.usage else None
                entry.update(raw=raw,usage=usage,finish_reason=response.choices[0].finish_reason)
                if not usage or response.choices[0].finish_reason != 'stop':
                    raise ValueError('Missing usage or truncated decomposition')
                # Ported redecompose.py extraction/validation, preserving exact prompt.
                payload = raw[raw.find('{'):raw.rfind('}')+1]
                sub = json.loads(payload)['subquestions']
                if not self.valid(sub):
                    raise ValueError('Invalid decomposition')
                entry.update(status='success',plan=sub)
                atomic(path,entry)
                self.save(qid,sub,entry)
                return sub
            except Exception as error:
                last = error
                entry.update(status='failed',error=repr(error))
                atomic(path,entry)
        raise RuntimeError(f'Decomposition failed after two attempts: {qid}') from last

    @staticmethod
    def valid(plan):
        return isinstance(plan,list) and 1<=len(plan)<=4 and all(isinstance(q,str) and q.strip() for q in plan) and len(set(plan))==len(plan)

    def save(self,qid,plan,entry):
        self.store.update(qid,decomposed_questions=plan,decomposition_metadata={
            'model':self.model['chat_model'],'base_url':self.model['api_base'],
            'prompt_version':self.version,'prompt_sha256':self.prompt_hash,
            'usage':entry.get('usage'),'gold_used':False,'lazy_egr_only':True})
