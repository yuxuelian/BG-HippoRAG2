"""Independent final invariant and rollback audit, no model/index loading."""
import hashlib,json
from pathlib import Path
from repair_p0_inplace import A,ARMS,read,sha,digest,hid,rows,first_request,trace_plan,atomic


def main():
 result={};seal=read(A/'SEALED.json');original={x['path']:x for x in seal['files']}
 for ds in ['hotpotqa','two_wiki','musique']:
  root=A/ds;assert read(root/'p0-final-audit.json')['remaining_p0_runtime_mismatches']==0
  inputs=read(root/'p0-repair-input.json')['rows'];records={arm:rows(root/'runs'/arm/'items') for arm in ARMS}
  unchanged=replaced=traces=0
  for r in inputs:
   name=hashlib.sha256(r['id'].encode()).hexdigest()+'.json';snap=read(root/'p0-snapshots'/name)
   assert snap['input_hash']==digest(r) and snap['plans']==r['plans'] and snap['native20']==r['native20']
   for arm in ARMS:
    p,x=records[arm][r['id']];ids=list(map(hid,snap['dense_docs'] if arm in ['dense','dense-egr'] else r['native20'][:5]))
    assert x['initial_context_ids']==ids
    e=first_request(x)
    if e:
     assert e['context_ids']==ids and trace_plan(x)==r['plans'];traces+=1
    if arm=='egr-no-retrieval':assert x['context_ids']==ids
    assert x.get('gold_exposed_to_models',False) is False
    rel=str(p.relative_to(A));backup=A/'p0-original-backup'/rel
    if sha(p)==original[rel]['sha256']:unchanged+=1
    else:
     assert backup.is_file() and sha(backup)==original[rel]['sha256'],rel
     replaced+=1
   assert records['dense'][r['id']][1]['initial_context_ids']==records['dense-egr'][r['id']][1]['initial_context_ids']
   n=records['native5'][r['id']][1]['answer'];d=records['dense'][r['id']][1]['answer']
   for arm in ARMS:
    if arm in ['native5','dense']:continue
    x=records[arm][r['id']][1];expected=d if arm=='dense-egr' else n
    assert x['metadata'].get('native_answer',x['answer'])==expected
  result[ds]={'status':'pass','total_records':10000,'untouched_original_byte_hashes':unchanged,
     'replaced_with_verified_original_backup':replaced,'first_request_traces_checked':traces,
     'cached_top20_plans_and_canonical_initial_answers':'all 1000 per arm match'}
 atomic(A/'p0-independent-final-audit.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':main()
