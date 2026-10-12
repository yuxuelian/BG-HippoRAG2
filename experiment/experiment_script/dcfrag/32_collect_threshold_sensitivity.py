#!/usr/bin/env python3
"""Merge threshold full arms with read-only main .20; no model calls."""
import argparse,json
from pathlib import Path
from offline_analysis_common import read_results,qa_metrics

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--main-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 if a.output.exists():raise FileExistsError('Preserve prior summary')
 out={}
 for ds in ('hotpotqa','two_wiki','musique'):
  for family,arm in [('native','native20-sef'),('dcd','dcd-sef')]:
   rows=[]
   for tau in (.05,.1,.2,.3,.5):
    if tau==.2:directory=a.main_root/'full'/arm/ds;scope='main 2x2 full reused; no threshold QA rerun'
    else:directory=a.root/f'{family}-{ds}'/f'tau-{tau:.2f}';scope='threshold full v2'
    r,c=read_results(directory);q=qa_metrics(directory,[x['query_id'] for x in r]);m=json.loads((directory/'offline-metrics.json').read_text())
    rows.append({'threshold':tau,'n':len(r),'answer':m['answer_metrics'],'evidence':m['retrieval_metrics']['final_context'],'context':m['resource_metrics']['context'],'prompt_tokens_mean':m['resource_metrics']['tokens']['prompt_tokens']/len(r),'fallback_items':sum(bool(x.get('sef_empty_context_fallback')) for x in r),'source':str(directory.resolve()),'scope':scope})
   out[f'{ds}/{family}']=rows
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps({'families':out,'thresholds':[.05,.1,.2,.3,.5],'reuse':'.20 directly reuses matching main2x2 full result; never regenerated','limits':'Thresholds .05/.1/.3/.5 have separate QA batches; descriptive curve, no cross-threshold paired causality claim without deployment identity audit.'},indent=2));print(a.output)
if __name__=='__main__':main()
