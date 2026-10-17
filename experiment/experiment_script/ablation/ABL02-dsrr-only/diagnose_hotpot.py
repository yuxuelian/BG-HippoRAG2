"""Read-only post-runtime diagnosis; no model calls or index loading."""
import json,hashlib
from collections import Counter,defaultdict
from pathlib import Path
from hipporag.evaluation.qa_eval import QAExactMatch,QAF1Score
ROOT=Path(__file__).resolve()
ROOT=next(p for p in ROOT.parents if (p/'SEF').is_dir())
OWNER=ROOT/'experiment/experiment_results/ablation/ABL02-dsrr-only'
R=OWNER/'old-dsrr-full/hotpotqa'
OUT=OWNER/'diagnosis-hotpot';OUT.mkdir(exist_ok=True)
def load(p):return json.loads(p.read_text())
raw=[json.loads(l) for l in (ROOT/'experiment/shared/00_1000_query/hotpotqa.jsonl').read_text().splitlines()]
answers={x['id']:x.get('answers',x.get('answer')) for x in raw}
answers={k:v if isinstance(v,list) else [v] for k,v in answers.items()}
gold={}
for line in (ROOT/'experiment/shared/00_1000_query/hotpotqa.official_gold_evidence.jsonl').read_text().splitlines():
 x=json.loads(line);g=x.get('gold_evidence') or x['official_evidence'];gold[x['id']]={'chunk-'+hashlib.md5((e['title']+'\n'+e['text']).encode()).hexdigest() for e in g['evidence']}
ids=[x['id'] for x in raw]
def metrics(pred):
 em=QAExactMatch().calculate_metric_scores([answers[i] for i in ids],[pred[i] for i in ids])[1]
 f1=QAF1Score().calculate_metric_scores([answers[i] for i in ids],[pred[i] for i in ids])[1]
 return {i:{'em':e['ExactMatch'],'f1':f['F1']} for i,e,f in zip(ids,em,f1)}
baseline_root=ROOT/'experiment/experiment_results/unified-qa-full-01/hotpotqa/native-top20'
base={i:load(baseline_root/'items'/f'{i}.json') for i in ids};bm=metrics({i:x['answer'] for i,x in base.items()})
report={};examples={}
for c in ('C001','C101','C011','C111'):
 items={i:load(R/c/'items'/f'{i}.json') for i in ids};s=load(R/c/'summary-1000.json');mm={x['id']:x for x in s['per_item']}
 counters=Counter();reasons=Counter();groups=defaultdict(list);ex=defaultdict(list);component=Counter();input_counts=[];plans=Counter();new_gold_rounds=0;retrievals=0;empty_new=0;false_abstention=[]
 for i,x in items.items():
  z=x['result'];events=z['events'];g=gold[i];ini={p['id'] for p in x['initial_context']};final={p['id'] for p in z['context']};m=mm[i];b=bm[i]
  category='rescued' if not b['em'] and m['em'] else 'broken' if b['em'] and not m['em'] else 'both_correct' if b['em'] else 'both_wrong';counters[category]+=1
  reasons[z.get('failure_reason','sequential_success')]+=1
  flags={'fallback':z['fallback'],'sequential':z['completed_sequential'],'retrieval':z['rescue_rounds']>0,'no_retrieval':z['rescue_rounds']==0,'initial_full':g<=ini,'initial_missing':not g<=ini,'final_full':g<=final,'new_gold':bool((final-ini)&g),'unknown':z['answer']=='Unknown','baseline_correct':bool(b['em'])}
  for name,active in flags.items():
   if active:groups[name].append({'id':i,'em':m['em'],'f1':m['f1'],'delta':m['f1']-b['f1'],'baseline_em':b['em'],'broken':category=='broken','rescued':category=='rescued'})
  requests=[e for e in events if e['kind']=='request']
  input_counts.extend(e['input_tokens'] for e in requests if isinstance(e.get('input_tokens'),int))
  for call in z['calls']:component[call['component']]+=1
  for e in events:
   if e['kind']=='offline_decomposition':plans[len(e['subquestions'])]+=1
   if e['kind']=='retrieval':
    retrievals+=1;empty_new+=not bool(e['new_ids']);new_gold_rounds+=bool(set(e['new_ids'])&g)
   if e['kind']=='attempt' and not e['result']['answerable']:
    if g<=set(e['context_ids']):counters['abstentions_with_full_original_gold']+=1
  if category=='broken' and len(ex['broken'])<12:
   ex['broken'].append({'id':i,'question':x['question'],'gold':answers[i],'baseline':base[i]['answer'],'dsrr':z['answer'],'failure':z.get('failure_reason'),'rounds':z['rescue_rounds'],'initial_full':g<=ini,'history':z['history'],'plan':next((e['subquestions'] for e in events if e['kind']=='offline_decomposition'),None)})
  if category=='rescued' and len(ex['rescued'])<6:ex['rescued'].append({'id':i,'question':x['question'],'gold':answers[i],'baseline':base[i]['answer'],'dsrr':z['answer'],'rounds':z['rescue_rounds'],'initial_full':g<=ini})
  if z.get('failure_reason')=='context_budget_exhausted' and len(ex['context_overflow'])<4:ex['context_overflow'].append({'id':i,'question':x['question'],'rounds':z['rescue_rounds'],'answer':z['answer'],'history_len':len(z['history']),'budget_events':[e for e in events if 'budget' in e['kind']]})
 report[c]={'summary':{k:s[k] for k in ('em','f1','initial_fcr','fcr','rescue_rounds','fallback_count')},'baseline_em':sum(x['em'] for x in bm.values())/1000,'baseline_f1':sum(x['f1'] for x in bm.values())/1000,'paired_outcome':dict(counters),'failure_reasons':dict(reasons),'components':dict(component),'subquestion_count':dict(plans),'input_tokens':{'mean':sum(input_counts)/len(input_counts),'max':max(input_counts),'over7000':sum(n>7000 for n in input_counts)},'retrieval_events':retrievals,'no_new_passages_rounds':empty_new,'rounds_adding_official_gold':new_gold_rounds,'groups':{k:{'n':len(v),'em':sum(x['em'] for x in v)/len(v),'f1':sum(x['f1'] for x in v)/len(v),'delta_f1':sum(x['delta'] for x in v)/len(v),'broken':sum(x['broken'] for x in v),'rescued':sum(x['rescued'] for x in v)} for k,v in groups.items()}}
 examples[c]=dict(ex)
# Direct component comparisons within this DSRR-on experiment.
allitems={c:{i:load(R/c/'items'/f'{i}.json') for i in ids} for c in ('C001','C101','C011','C111')}
comparisons={}
for a,b in [('C001','C101'),('C001','C011'),('C101','C111'),('C011','C111')]:
 counts=Counter()
 for i in ids:
  x=allitems[a][i];y=allitems[b][i];xs={p['id'] for p in x['initial_context']};ys={p['id'] for p in y['initial_context']};g=gold[i]
  counts['same_initial_set']+=xs==ys;counts['added_gold']+=bool((ys-xs)&g);counts['lost_gold']+=bool((xs-ys)&g)
 comparisons[a+'->'+b]=dict(counts)
(OUT/'diagnostics.json').write_text(json.dumps({'arms':report,'component_comparisons':comparisons},ensure_ascii=False,indent=2)+'\n')
(OUT/'examples.json').write_text(json.dumps(examples,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'arms':report,'component_comparisons':comparisons},ensure_ascii=False,indent=2))
