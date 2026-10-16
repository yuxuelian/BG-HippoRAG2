#!/usr/bin/env python3
"""Offline duplicate-seed feedback audit; zero model/API calls."""
from pathlib import Path
from collections import Counter
import hashlib,json
import pyarrow.parquet as pq
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
OWNER=Path(__file__).resolve().parents[1]
def load(p):return json.loads(p.read_text())
def main():
    if OWNER.name!='NR01-r2':raise ValueError('Owned analysis')
    out={};cases=[]
    for ds in ('hotpotqa','two_wiki','musique'):
        folder=OWNER/ds;s=load(folder/'summary-100.json');metrics={r['id']:r for r in s['arms']['rescue3']['per_item']};counts=Counter();new_counts=[]
        for i in [r['id'] for r in s['arms']['rescue3']['per_item']]:
            row=load(folder/'items'/f'{i}.json');b=row['arms']['rescue3']
            if b.get('failure_reason')!='duplicate_seed':continue
            counts['duplicate_stopped_questions']+=1
            events=b['events'];stop=next(e for e in reversed(events) if e['kind']=='rescue_stop' and e['reason']=='duplicate_seed');step=stop['step']
            retrievals=[e for e in events if e['kind']=='retrieval' and e['step']==step]
            # The last seed request belongs to the stopped subquestion.
            seed_requests=[e for e in events if e['kind']=='request' and e['component']=='seed'];last=json.loads(seed_requests[-1]['messages'][1]['content'])
            responses=[json.loads(e['raw'])['query_seed'] for e in events if e['kind']=='response' and e['component']=='seed']
            final=[p['id'] for p in b['context']]
            counts['last_retrieval_zero_new']+=bool(retrievals and not retrievals[-1]['new_ids'])
            counts['last_retrieval_positive_new']+=bool(retrievals and retrievals[-1]['new_ids'])
            counts['no_retrieval_for_failed_step']+=not retrievals
            counts['final_fcr1']+=metrics[i]['fcr'];counts['final_em1']+=metrics[i]['em']
            counts['fallback_unknown']+=b['answer']=='Unknown'
            counts['early_stop_before_three_retrievals']+=len(retrievals)<3
            counts['at_three_retrievals_for_failed_step']+=len(retrievals)==3
            counts['prompt_has_retrieval_feedback']+='retrieval_feedback' in last
            counts['prompt_has_failure_reason']+='failure_reason' in last
            new_counts.extend(len(r['new_ids']) for r in retrievals)
            cases.append({'dataset':ds,'id':i,'original_question':row['question'],'failed_subquestion':last['current_question'],'history':last['completed_qa'],
                          'seeds_all_steps':responses,'failed_step_retrievals':retrievals,'final_answer':b['answer'],'metrics':metrics[i],
                          'seed_input_fields':list(last),'last_context_ids':[r['passage_id'] for r in last['context_all']]})
        out[ds]={'counts':dict(counts),'failed_step_retrieval_new_counts':new_counts}
    dest=OWNER/'seed-diagnosis';dest.mkdir(exist_ok=True)
    (dest/'diagnostics.json').write_text(json.dumps({'datasets':out,'cases':cases},ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(out,indent=2))
if __name__=='__main__':main()
