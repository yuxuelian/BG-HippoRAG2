"""Fail if any experiment input points outside this worktree.

Scans site manifests and run manifests for absolute paths, and checks that the
shared root, prepared projections and snapshots all live under the worktree.
Exit code 1 on any external reference.
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'experiment/experiment_results/dense-egr'
KEYS = ('runtime', 'subqueries', 'index_root', 'index_manifest', 'baseline_snapshot')


def external(value):
    return isinstance(value, str) and value.startswith('/') and not value.startswith(str(ROOT))


def main():
    bad, historical = [], []
    live_prefixes = ('site-manifests', 'prepared', 'same-evidence/snapshots')
    for p in sorted(OUT.rglob('*.json')):
        if '/cache/' in str(p):
            continue
        rel = str(p.relative_to(OUT))
        bucket = bad if rel.startswith(live_prefixes) else historical
        try:
            x = json.loads(p.read_text())
        except (json.JSONDecodeError, UnicodeDecodeError):
            continue
        if not isinstance(x, dict):
            continue
        for k in KEYS:
            if external(x.get(k)):
                bucket.append((str(p.relative_to(ROOT)), k, x[k]))
        cfg = x.get('base_config') or {}
        for k, v in cfg.items():
            if external(v):
                bucket.append((str(p.relative_to(ROOT)), 'base_config.' + k, v))
    for p in sorted(OUT.rglob('*.jsonl')):
        if '/items/' in str(p) or p.name.startswith('runtime'):
            continue
        for line in p.read_text().splitlines()[:1]:
            if external(line):
                bad.append((str(p.relative_to(ROOT)), 'jsonl', line[:80]))
    shared = ROOT / 'experiment/shared'
    assert shared.is_dir(), f'missing shared root {shared}'
    for required in ('00_1000_query', '01_corpora', '02_indexs'):
        assert (shared / required).is_dir(), f'missing {required} under {shared}'
    print(json.dumps({'worktree': str(ROOT), 'shared': str(shared),
                      'live_external_references': len(bad),
                      'completed_run_records_referencing_old_paths': len(historical),
                      'note': 'historical run manifests are provenance; live inputs must be local'}, indent=2))
    for item in bad[:20]:
        print('EXTERNAL', *item)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
