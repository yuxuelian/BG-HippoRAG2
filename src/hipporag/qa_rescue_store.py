"""Optional per-question atomic persistence; no dataset/gold/index writes."""
import hashlib
import json
from pathlib import Path


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def atomic_json(path, obj):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix('.tmp')
    temp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    temp.replace(path)


class QueryStore:
    def __init__(self, root, question, contract):
        self.root = Path(root).resolve()
        self.id = hashlib.sha256(question.encode()).hexdigest()
        self.question = question
        self.fingerprint = digest({'question': question, 'contract': contract})
        self.events = []; self.path = self.root / 'items' / f'{self.id}.json'
        meta = self.root / 'contracts' / f'{self.id}.json'
        data = {'question': question, 'contract': contract, 'fingerprint': self.fingerprint}
        if meta.exists() and json.loads(meta.read_text()) != data:
            raise ValueError('Changed query contract; select a new trace directory')
        if not meta.exists(): atomic_json(meta, data)

    def completed(self):
        if not self.path.exists(): return None
        try: result = json.loads(self.path.read_text())
        except (OSError, ValueError): return None
        if result.get('status') != 'success' or result.get('fingerprint') != self.fingerprint:
            raise ValueError('Incompatible persisted result')
        return result['result']

    def emit(self, event):
        self.events.append(event)
        atomic_json(self.root / 'traces' / f'{self.id}.json', {'fingerprint': self.fingerprint, 'events': self.events})

    def save(self, result):
        atomic_json(self.path, {'status': 'success', 'fingerprint': self.fingerprint,
                    'question': self.question, 'result': result})
