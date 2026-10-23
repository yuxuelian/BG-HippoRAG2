"""Offline provenance lookup; distinguishes historical experiment from new seed42 data."""
import argparse
import hashlib
import json
from pathlib import Path


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    assert not a.output.exists()
    root=Path(__file__).resolve().parents[3]
    shared=root/'experiment/shared/00_1000_query'
    report=json.loads((shared/'sampling_report.json').read_text())
    outputs={}
    for ds,rel in [('hotpotqa','hotpot_qa/distractor/validation-00000-of-00001.parquet'),('two_wiki','2wikimultihopqa/dev.json'),('musique','musique/musique_ans_v1.0_dev.jsonl')]:
        src=Path('/home/kaibo/original_dataset')/rel
        if src.suffix=='.parquet':
            import pyarrow.parquet as pq
            t=pq.read_table(src);ids=t.column('id').to_pylist();count=t.num_rows
        elif src.suffix=='.json':
            data=json.loads(src.read_text());ids=[r.get('_id',r.get('id')) for r in data];count=len(data)
        else:
            data=[json.loads(l) for l in src.open()];ids=[r['id'] for r in data];count=len(data)
        selected=[json.loads(l) for l in (shared/(ds+'.jsonl')).open()]
        target_ids=[r['id'] for r in selected]
        assert len(target_ids)==len(set(target_ids))==1000 and set(target_ids)<=set(ids)
        assert count==report['datasets'][ds]['source_rows']
        outputs[ds]=dict(source=str(src),source_rows=count,source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                        selected=1000,all_ids_in_split=True,ordered_id_sha256=hashlib.sha256('\n'.join(target_ids).encode()).hexdigest(),
                        shared_sha256=hashlib.sha256((shared/(ds+'.jsonl')).read_bytes()).hexdigest(),
                        recorded_sampling=report['datasets'][ds],recorded_seed=report['seed'],
                        caveat='Sampling report is historical authority; no claim that new seed42 sample was used')
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(outputs,ensure_ascii=False,indent=2));print(json.dumps(outputs,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
