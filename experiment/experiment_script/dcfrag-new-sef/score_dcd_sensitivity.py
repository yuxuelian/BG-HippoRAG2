#!/usr/bin/env python3
"""Offline Gold-after-runtime sensitivity scoring; no answer generation claims."""
import argparse
from pathlib import Path
from collections import defaultdict
from offline_analysis_common import DATASETS,read_results,gold,evidence,aggregate_evidence,write_outputs


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=DATASETS,required=True);p.add_argument('--run-dir',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    rows,contract=read_results(a.run_dir)
    if contract['dataset']!=a.dataset:raise ValueError('Dataset mismatch')
    gold_map=gold(a.dataset);groups=defaultdict(list);per=[]
    for row in rows:
        g=gold_map[row['query_id']]
        if not g:raise ValueError('Empty gold set')
        metrics={name:evidence(v['merged_keys'],g) for name,v in row['variants'].items()}
        for name,value in metrics.items():groups[name].append(value)
        per.append({'query_id':row['query_id'],'variants':metrics})
    write_outputs(a.output,{'dataset':a.dataset,'n':len(rows),'variants':{k:aggregate_evidence(v) for k,v in groups.items()},'answer_em_f1':'N/A: retrieval-only experiment; requires separately frozen QA replay to claim answer changes','runtime_gold_access':'none','gold_access':'offline_after_runtime'},per)
if __name__=='__main__':main()
