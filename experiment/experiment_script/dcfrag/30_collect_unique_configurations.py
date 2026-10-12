#!/usr/bin/env python3
"""Offline audit of30 unique dataset/configuration conditions, no model calls."""
import argparse,csv,json,statistics
from pathlib import Path
from offline_analysis_common import read_results,qa_metrics,gold,final_keys,evidence,write_outputs
from paired_statistics import bootstrap_delta
import numpy as np


def main():
    p=argparse.ArgumentParser();p.add_argument('--budget-root',type=Path,required=True)
    p.add_argument('--random-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    configs=[('native-top5','native-top5'),('native-top10','native-top10'),('native-top-x','native-matched'),
             ('native-dense-sef','native-sef'),('native-all','native-all'),('dcd-top-x','dcd-matched'),
             ('dcd-dense-sef','dcd-sef'),('dcd-all','dcd-all'),('native-random-sef','native-random'),('dcd-random-sef','dcd-random')]
    report=[];per=[];comparisons=[]
    for ds in ('hotpotqa','two_wiki','musique'):
        gm=gold(ds);runs={};scores={};identities={}
        for name,arm in configs:
            root=a.random_root if 'random-sef' in name else a.budget_root
            directory=root/'full'/arm/ds
            if not (directory/'closed.json').exists():raise ValueError(f'Incomplete {directory}')
            rows,c=read_results(directory);ids=[r['query_id'] for r in rows]
            if len(rows)!=1000:raise ValueError('Require1000canonical items')
            qa=qa_metrics(directory,ids);ident=json.loads((directory/'identity.json').read_text())
            if any(r.get('fingerprint')!=c['fingerprint'] for r in rows):raise ValueError('Mixed fingerprints')
            if any(not (directory/'results'/f.name).exists() for f in (directory/'failed').glob('*.json')):raise ValueError('Unresolved failures')
            summary=json.loads((directory/'offline-metrics.json').read_text())
            em=statistics.mean(qa[q]['answer']['em'] for q in ids);f1=statistics.mean(qa[q]['answer']['token_f1'] for q in ids)
            if abs(em-summary['answer_metrics']['em'])>1e-10 or abs(f1-summary['answer_metrics']['token_f1'])>1e-10:raise ValueError('Aggregate mismatch')
            evid=[evidence(final_keys(r),gm[r['query_id']]) for r in rows];counts=[len(final_keys(r)) for r in rows]
            fallback=sum(bool(r.get('conditional_fallback')) for r in rows)
            row={'dataset':ds,'configuration':name,'n':1000,'em':em,'token_f1':f1,
                 'evidence_recall':statistics.mean(x['evidence_recall'] for x in evid),'fcr':statistics.mean(x['fcr'] for x in evid),
                 'mean_context_count':statistics.mean(counts),'mean_prompt_tokens':summary['resource_metrics']['tokens']['prompt_tokens']/1000,
                 'conditional_recovery_items':fallback,'source':str(directory.resolve()),'cost_scope':'QA replay; upstream and historical failed token ledger incomplete'}
            report.append(row);runs[name]=rows;scores[name]=qa;identities[name]=ident
            per.extend({'dataset':ds,'configuration':name,'query_id':r['query_id'],'context_count':len(final_keys(r)),**qa[r['query_id']]['answer']} for r in rows)
        for family in ('native','dcd'):
            base=family+'-top-x';dense=family+'-dense-sef';random=family+'-random-sef'
            for before,after in ((base,dense),(dense,random)):
                br=runs[before];ar=runs[after]
                for b,f in zip(br,ar):
                    if b['query_id']!=f['query_id'] or b['question']!=f['question'] or b['merged_passage_keys']!=f['merged_passage_keys']:
                        raise ValueError('Different paired snapshot')
                    if before==base and len(final_keys(b))!=len(final_keys(f)):raise ValueError('Matched count violation')
                for k in ('generation','system_prompt','index_fingerprint','text_sha256','parser_sha256'):
                    if identities[before][k]!=identities[after][k]:raise ValueError('Different configured identity')
                delta=np.array([scores[after][r['query_id']]['answer']['token_f1']-scores[before][r['query_id']]['answer']['token_f1'] for r in br])
                comparisons.append({'dataset':ds,'comparison':after+' minus '+before,'n':1000,'f1_delta':float(delta.mean()),
                  'bootstrap95ci':bootstrap_delta(delta,42,10000),'configured_identity_matches':True,
                  'live_deployment_identity':'not established across historical batches; descriptive comparison only'})
    write_outputs(a.output,{'conditions':report,'paired_comparisons':comparisons,'n_unique_conditions':30,'no_new_model_calls':True,
        'limits':'Unadjusted intervals, no noninferiority claim. Unique configurations use declared historical source roots; do not average independent reruns into one row. Conditional recovery is explicit; successful usage excludes original failed tokens.'},per)
    with (a.output/'conditions.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(report[0]));w.writeheader();w.writerows(report)
    lines=['#30 unique configuration conditions','','| Dataset | Config | EM | F1 | E-R | FCR | K | Prompt tokens | Recovery |','|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for x in report:lines.append(f"| {x['dataset']} | {x['configuration']} | {x['em']:.4f} | {x['token_f1']:.4f} | {x['evidence_recall']:.4f} | {x['fcr']:.4f} | {x['mean_context_count']:.3f} | {x['mean_prompt_tokens']:.2f} | {x['conditional_recovery_items']} |")
    lines+=['','No new calls. Historical deployment/batch identity not established; token totals exclude failed attempts.']
    (a.output/'report.md').write_text('\n'.join(lines)+'\n');print(a.output/'report.md')


if __name__=='__main__':main()
