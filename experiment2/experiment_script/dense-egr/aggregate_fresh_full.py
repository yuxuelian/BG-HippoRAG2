"""Offline five-table HotpotQA report; never invokes models. SF1 deliberately null."""
import json,statistics,hashlib
from pathlib import Path
from common import OUTPUT,atomic
from score_generic import em,f1,md5

def read(p):return json.loads(Path(p).read_text())
def main():
 root=OUTPUT/'full1000-fresh-v1';gold={g['id']:g for g in map(json.loads,(Path('experiment2/shared/00_1000_query/hotpotqa.official_gold_evidence.jsonl')).read_text().splitlines())}
 runtime=[json.loads(l) for l in (root/'prepared/runtime.jsonl').read_text().splitlines()];ids={r['id'] for r in runtime};assert len(ids)==1000
 results={}
 for label,runid,arm in [(a,'full1000-fresh-v1',a) for a in ['native5','dense','egr','dense-egr','full-chain','egr-no-retrieval']]+[(v,f'full1000-fresh-{v}-v1','egr') for v in ['k1','k5','b1','b3']]:
  run=OUTPUT/runid/'hotpotqa'/arm/'full';m=read(run/'run-manifest.json');items=[read(p) for p in (run/'items').glob('*.json')]
  assert m['status']=='complete' and m['completed']==1000 and m['reused']==0 and {x['id'] for x in items}==ids and not m.get('failed_ids')
  assert m['qa_usage']['errors']==0 and m['retrieval_usage']['errors']==0
  s=read(OUTPUT/'scored'/runid/'hotpotqa'/arm/'summary.json')
  lat=sorted(x['elapsed_seconds'] for x in items)
  results[label]={**s,'sf1':None,'initial_k':statistics.mean(len(x['initial_context_ids']) for x in items),'final_k':statistics.mean(len(x['context_ids']) for x in items),'qa_calls':m['qa_usage']['completed'],'prompt_tokens':m['qa_usage']['prompt_tokens'],'completion_tokens':m['qa_usage']['completion_tokens'],'p50_seconds':statistics.median(lat),'p95_seconds':lat[949],'run':str(run),'protocol_events':{}}
  for x in items:
   assert x['gold_exposed_to_models'] is False
 paired=read(root/'frozen-scores.json');rows=[read(p) for p in (root/'frozen-egr/items').glob('*.json')];assert {x['id'] for x in rows}==ids
 tp=fp=wrong=repairs=harm=changed=fixed=broken=0;recalls=[];complete=[]
 for x in rows:
  g=gold[x['id']];b=em(x['baseline_answer'],g['answers']);a=em(x['answer'],g['answers']);wrong+=not b
  tp+=x['routed'] and not b;fp+=x['routed'] and b;repairs+=not b and a;harm+=b and not a
  evidence={md5(v['title'],v['text']) for v in g['gold_evidence']['evidence']};assert evidence
  recalls.append(len(evidence&set(x['context_ids']))/len(evidence));complete.append(evidence<=set(x['context_ids']))
  for e in x.get('egr',{}).get('egr',{}).get('events',[]):
   if e.get('kind')=='answer_consistency_check':
    before,after=e['before'],e['after'];changed+=before!=after;fixed+=not em(before,g['answers']) and em(after,g['answers']);broken+=em(before,g['answers']) and not em(after,g['answers'])
 gate={'routed':tp+fp,'true_positive':tp,'false_positive':fp,'baseline_wrong':wrong,'precision':tp/(tp+fp),'recall':tp/wrong,'repair_rate':repairs/wrong,'correct_to_wrong':harm,'verifier_changed':changed,'verifier_fixed':fixed,'verifier_broken':broken}
 paired.update(sf1=None,final_recall=statistics.mean(recalls),final_fcr=statistics.mean(complete),gate=gate)
 cov=read(OUTPUT/'coverage/full1000-fresh-v1/hotpotqa-native10.json');assert set(cov)==ids
 cr=[];cf=[]
 for i,c in cov.items():
  e={md5(v['title'],v['text']) for v in gold[i]['gold_evidence']['evidence']};assert len(c)==10 and len(set(c))==10;cr.append(len(e&set(c))/len(e));cf.append(e<=set(c))
 coverage={'n':1000,'final_recall':statistics.mean(cr),'final_fcr':statistics.mean(cf),'em':None,'token_f1':None,'sf1':None}
 report={'count':1000,'historical_smoke_reused':0,'sf1_policy':'deferred; later score EM=0 only','conditions':results,'paired':paired,'native10':coverage,'baseline_references':'Paper HippoRAG2/CatRAG/PropRAG rows are existing independent 1000-question references, not rerun by this Dense/EGR experiment.'}
 atomic(root/'paper-tables.json',report)
 lines=['# HotpotQA fresh 1000: five-table experimental results','', 'All local QA arms use the specified sealed Qwen index, 1000 unique IDs, zero historical smoke reuse. SF1 is intentionally blank. Values below are percentages unless stated otherwise.','', '## Tables 1 / 2 / 4 / 5: primary, ablation, controls, sensitivity and costs','', '|Condition|EM|F1|SF1|E-R|FCR|Initial K|Final K|QA calls|Input tokens|Output tokens|P95 seconds|','|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|']
 for k,s in results.items():lines.append(f"|{k}|{100*s['em']:.2f}|{100*s['token_f1']:.2f}|--|{100*s['final_recall']:.2f}|{100*s['final_fcr']:.2f}|{s['initial_k']:.3f}|{s['final_k']:.3f}|{s['qa_calls']}|{s['prompt_tokens']}|{s['completion_tokens']}|{s['p95_seconds']:.3f}|")
 lines+=['',f"Native10 retrieval-only: E-R {100*coverage['final_recall']:.2f}, FCR {100*coverage['final_fcr']:.2f}; EM/F1/SF1 not evaluated (matching paper retrieval-only design).",'', '## Table 3: frozen Native answer + initial Top-5',json.dumps(paired,ensure_ascii=False,indent=2),'','## Scope and provenance','- Frozen pairing reuses only this NEW 1000-item Native baseline, not historical smoke outputs. Bridge retrieval may alter final evidence; this is not a fixed-final-evidence generation-only comparison.','- Main-table external baseline references were already 1000-question independent runs; no claim of same-configuration causal superiority.','- P95 is per-question elapsed wall time under ten workers; process-global phase counters are not interpreted as per-question timings.','- Generation cost uses actual QA-client usage; fact-filter usage is separate in JSON; planner and semantic-judge costs are not included in QA tokens.','- User explicitly approved direct-full with no smoke gates.']
 (root/'paper-tables.md').write_text('\n'.join(lines)+'\n')
 print(root/'paper-tables.md')
if __name__=='__main__':main()
