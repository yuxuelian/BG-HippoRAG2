#!/usr/bin/env python3
"""Paired Dense-minus-Random SEF report; model references intentionally differ."""
import argparse,json,sys
from pathlib import Path
import numpy as np
from budget_control_runtime import ROOT,owned_output,atomic
sys.path.insert(0,str(ROOT/'experiment/experiment_script/dcfrag-new-sef'))
from offline_analysis_common import read_results,qa_metrics
from paired_statistics import bootstrap_delta,binary_test


def main():
    p=argparse.ArgumentParser();p.add_argument('--random-dir',type=Path,required=True);p.add_argument('--dense-dir',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    dirs=[owned_output(d,[]) for d in (a.random_dir,a.dense_dir)];output=owned_output(a.output,dirs)
    if output.exists():raise FileExistsError('Preserve prior report')
    identities=[json.loads((d/'identity.json').read_text()) for d in dirs]
    for key in ('dataset','family','mode','limit','generation','system_prompt','index_fingerprint','text_sha256','source_snapshot','parser_sha256'):
        if identities[0][key]!=identities[1][key]:raise ValueError(f'Unmatched {key}')
    if identities[0]['mode']!='sef':raise ValueError('Expected model-replacement SEF arms')
    runs=[read_results(d)[0] for d in dirs];ids=[r['query_id'] for r in runs[0]]
    if ids!=[r['query_id'] for r in runs[1]]:raise ValueError('Different ordered IDs')
    if any(b['merged_passage_keys']!=a['merged_passage_keys'] or b['question']!=a['question'] for b,a in zip(*runs)):
        raise ValueError('Different candidate pool/question')
    metrics=[qa_metrics(d,ids) for d in dirs];delta=np.array([metrics[1][q]['answer']['token_f1']-metrics[0][q]['answer']['token_f1'] for q in ids])
    report={'comparison':'Dense-SEF minus Random-SEF','n':len(ids),'f1_delta':float(delta.mean()),
            'bootstrap95ci':bootstrap_delta(delta,42,10000),
            'em_test':binary_test([metrics[0][q]['answer']['em'] for q in ids],[metrics[1][q]['answer']['em'] for q in ids]),
            'same_ordered_candidate_pool':True,'same_generation_config':True,'equal_context_count_required':False,
            'metrics':{name:json.loads((d/'offline-metrics.json').read_text()) for name,d in zip(('random','dense'),dirs)},
            'model_references':{name:i['sef_snapshot'] for name,i in zip(('random','dense'),identities)},
            'limits':'Unadjusted descriptive paired statistics, not noninferiority. Filtering/model upstream cost not included in QA replay metrics. No test-Gold tuning.'}
    output.parent.mkdir(parents=True,exist_ok=True);atomic(output,report);print(output)


if __name__=='__main__':main()
