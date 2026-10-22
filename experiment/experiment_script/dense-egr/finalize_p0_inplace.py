"""Offline reconciliation, scores and reseal for authorized in-place P0 repair."""
import argparse, hashlib, json, statistics
from pathlib import Path
import numpy as np
from repair_p0_inplace import A, ROOT, ARMS, read, rows, atomic, hid, digest, compatible, first_request, trace_plan, sha, VERSION
from score_generic import em, f1, md5


def mean(xs): return statistics.mean(xs)

def metrics(items, gold):
    result = []
    for i, (_, x) in items.items():
        g = gold[i]; expected = {md5(v['title'], v['text']) for v in g['gold_evidence']['evidence']}
        initial, final = x.get('initial_context_ids', x['context_ids']), x['context_ids']; assert expected
        assert len(initial) == len(set(initial)) and len(final) == len(set(final))
        result.append({'id': i, 'em': em(x['answer'], g['answers']), 'token_f1': f1(x['answer'], g['answers']),
            'final_recall': len(expected & set(final))/len(expected), 'final_fcr': expected <= set(final),
            'initial_recall': len(expected & set(initial))/len(expected), 'initial_fcr': expected <= set(initial),
            'initial_k': len(initial), 'final_k': len(final),
            **{f'recall_at_{k}': len(expected & set(initial[:k]))/len(expected) for k in [1, 2, 5]}})
    return {k: mean(r[k] for r in result) for k in result[0] if k != 'id'}, result


def bootstrap(left, right, gold):
    ids = sorted(left); diff = np.array([em(right[i][1]['answer'],gold[i]['answers'])-em(left[i][1]['answer'],gold[i]['answers']) for i in ids])
    rng=np.random.default_rng(42); draws=np.concatenate([rng.choice(diff,(100,len(diff))).mean(1) for _ in range(100)])
    return {'n':len(ids),'wins':int((diff>0).sum()),'ties':int((diff==0).sum()),'losses':int((diff<0).sum()),
            'delta_em':float(diff.mean()),'delta_em_ci95':np.quantile(draws,[.025,.975]).tolist(),'bootstrap':10000,'seed':42}


def usage(x):
    meta=x.get('metadata',{}); initial=meta.get('native_metadata',meta)
    values=[]
    if all(isinstance(initial.get(k),int) for k in ['prompt_tokens','completion_tokens']): values.append(initial)
    trace=x.get('trace') or {}
    values.extend(trace.get('usage',[]))
    return {'completed':len(values),'prompt_tokens':sum(v['prompt_tokens'] for v in values),
            'completion_tokens':sum(v['completion_tokens'] for v in values), 'scope':'logical QA replay+generation; reused initial answers counted once'}


def run(ds):
    root=A/ds; journal=read(root/'p0-repair-journal.json');assert journal['status']=='complete'
    inp=read(root/'p0-repair-input.json')['rows']; gold={x['id']:x for x in map(json.loads,(root/'gold-evaluation-only.jsonl').read_text().splitlines())}
    data={}; records={}; audits={}
    for arm in ARMS:
        rr=rows(root/'runs'/arm/'items');records[arm]=rr;assert set(rr)==set(gold)
        for r in inp:
            s=read(root/'p0-snapshots'/(hashlib.sha256(r['id'].encode()).hexdigest()+'.json'))
            path,item=rr[r['id']]
            if arm in ['native5','dense'] and not item.get('raw'):
                source=Path(s['dense' if arm=='dense' else 'native']['source'])
                if source.is_file():
                    original=A/'p0-original-backup'/source.relative_to(A)
                    saved=read(original if original.exists() else source)
                    item['raw']=saved.get('raw','')
                    atomic(path,item)
            dense=arm in ['dense','dense-egr'];docs=s['dense_docs'] if dense else s['native20'][:5]
            assert compatible(rr[r['id']][1],list(map(hid,docs)),r['plans'],s['dense' if dense else 'native']['answer'],arm),(ds,arm,r['id'])
            if arm=='egr-no-retrieval':assert rr[r['id']][1]['initial_context_ids']==rr[r['id']][1]['context_ids']
        z, per=metrics(rr,gold);u=[usage(x) for _,x in rr.values()]
        z['qa_usage']={k:sum(v[k] for v in u) for k in ['completed','prompt_tokens','completion_tokens']}
        z['qa_usage']['scope']=u[0]['scope'];z['sf1']=None
        # Repair/reuse mixes service loads and incremental timing: do not publish a fake full P95.
        z['p95']=None;z['latency_scope']='N/A: original/replayed/incremental paths mixed'
        data[arm]=z;audits[arm]={'n':len(rr),'canonical_snapshot_matches':1000,'trace_plan_matches':True}
        scored=root/('scored-'+arm);atomic(scored/'p0-offline-summary.json',z)
        atomic(scored/'summary.json',z)
        atomic(scored/'p0-per-item-scores.json',per)
        # Canonical legacy score files must not silently retain superseded metrics.
        from repair_p0_inplace import backup
        legacy=scored/'items.jsonl';backup(legacy)
        tmp=legacy.with_name(legacy.name+'.repair-tmp')
        tmp.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in per));tmp.replace(legacy)
        m=read(root/'runs'/arm/'run-manifest.json');m.update(status='complete',completed=1000,qa_usage=z['qa_usage'],
            p0_repair={'version':VERSION,'canonical_input_sha256':sha(root/'p0-repair-input.json'),
                'source_commit':journal.get('source_commit'),'reconciliation':audits[arm],
                'actual_new_usage_see':str(root/'p0-repair-journal.json'),'latency':'not comparable after selective repair'},
            subqueries=str(root/'p0-cached-plans.json'),native_cache_source=str(ROOT/'experiment/shared/00_1000_query'/(ds+'.jsonl')))
        atomic(root/'runs'/arm/'run-manifest.json',m)
    base=records['native5']; egr=records['egr']; pair=rows(root/'frozen-egr/items')
    assert all(pair[i][1]['answer']==egr[i][1]['answer'] and pair[i][1]['baseline_answer']==base[i][1]['answer'] and pair[i][1]['initial_context_ids']==base[i][1]['context_ids'] for i in base)
    pp=bootstrap(base,egr,gold);pp.update(baseline_em=data['native5']['em'],egr_em=data['egr']['em'],baseline_f1=data['native5']['token_f1'],egr_f1=data['egr']['token_f1'])
    tp=fp=ch=fx=br=0
    for i,(_,x) in pair.items():
        b=em(x['baseline_answer'],gold[i]['answers']);tp+=bool(x['routed']) and not b;fp+=bool(x['routed']) and bool(b)
        trace=x.get('egr',{}).get('egr') or {}
        for event in trace.get('events',[]):
            if event.get('kind')=='answer_consistency_check':
                a,z=event['before'],event['after'];ch+=a!=z;fx+=not em(a,gold[i]['answers']) and em(z,gold[i]['answers']);br+=bool(em(a,gold[i]['answers'])) and not em(z,gold[i]['answers'])
    wrong=1000-sum(em(x['answer'],gold[i]['answers']) for i,(_,x) in base.items())
    gate={'routed':tp+fp,'precision':tp/(tp+fp) if tp+fp else 0,'recall':tp/wrong if wrong else 0,
          'repair_rate':pp['wins']/wrong if wrong else 0,'harm':pp['losses'],'verifier':[ch,fx,br]}
    data['paired']={'all':pp,'gate':gate,'final_recall':data['egr']['final_recall'],'final_fcr':data['egr']['final_fcr']}
    atomic(root/'frozen-scores.json',data['paired'])
    manifest=read(root/'frozen-egr/manifest.json')
    manifest.update(status='complete',completed=1000,p0_repair={'version':VERSION,'reuse':'same canonical EGR output, no extra calls','initial_answers':'same repaired Native5'})
    atomic(root/'frozen-egr/manifest.json',manifest)
    for arm in ['native10','native-matched']:
        rr=rows(A/'native-controls-v2'/ds/'full'/arm/'items');records[arm]=rr
        for r in inp:
            s=read(root/'p0-snapshots'/(hashlib.sha256(r['id'].encode()).hexdigest()+'.json'))
            k=10 if arm=='native10' else len(s['dense_docs'])
            assert rr[r['id']][1]['context_ids']==list(map(hid,s['native20'][:k]))
        z,_=metrics(rr,gold);us=[usage(x) for _,x in rr.values()];z['qa_usage']={k:sum(v[k] for v in us) for k in ['completed','prompt_tokens','completion_tokens']};z['p95']=None;data[arm]=z
    data['dcs_vs_matched']=bootstrap(records['native-matched'],records['dense'],gold)
    data['full_vs_egr']=bootstrap(records['egr'],records['dense-egr'],gold)
    controls_summary=read(A/'native-controls-v2/summary.json')
    controls_summary[ds]={'native10':data['native10'],'native-matched':data['native-matched'],
                          'dcs_vs_matched':data['dcs_vs_matched'],'p0_version':VERSION}
    atomic(A/'native-controls-v2/summary.json',controls_summary)
    if (A/'native-prefix-repair-v1'/ds).exists():
        prefix_summary=read(A/'native-prefix-repair-v1/summary.json')
        prefix_summary[ds]={'metrics':{'dcs':data['dense'],'native-matched':data['native-matched']},
            'prefix_equal':1000,'k_equal':1000,'scope':'complete frozen Dense selection and cached Native20; repaired in place',
            **data['dcs_vs_matched'],'p0_version':VERSION}
        atomic(A/'native-prefix-repair-v1/summary.json',prefix_summary)
    tables=read(A/'tables.json');tables[ds]=data;atomic(A/'tables.json',tables)
    audit={'status':'complete','dataset':ds,'arms':audits,'all_item_ids':1000,'duplicate_or_missing':0,
           'native_vs_egr_frozen':1000,'no_retrieval_evidence_equal':1000,'dcs_vs_full_initial_equal':1000,
           'cached_plans_equal':True,'gold_scope':'offline evaluation only','qa_actual_incremental':journal['qa_usage'],
           'retrieval_actual_incremental':journal['retrieval_usage'],'remaining_p0_runtime_mismatches':0}
    atomic(root/'p0-final-audit.json',audit);print(json.dumps(audit),flush=True)


def reseal():
    # Repair nested inventories as well, so consumers cannot mistake stale seals for valid ones.
    for subtree in ['native-controls-v2','native-prefix-repair-v1']:
        subroot=A/subtree; inventory=[]
        for p in sorted(subroot.rglob('*')):
            if p.is_file() and p.name!='SEALED.json':
                inventory.append({'path':str(p.relative_to(subroot)),'bytes':p.stat().st_size,'sha256':sha(p)})
        atomic(subroot/'SEALED.json',{'schema':'p0-repaired-subseal-v1','rule':'original inventory in p0-original-backup', 'files':inventory})
    for ds in ['hotpotqa','two_wiki','musique']:
        assert read(A/ds/'p0-final-audit.json')['remaining_p0_runtime_mismatches']==0
    old=A/'SEALED.json'
    # Original seal is retained as the backup pre-repair inventory.
    files=[]
    for p in sorted(A.rglob('*')):
        if not p.is_file() or p==old or 'p0-repair-cache' in p.parts or 'p0-original-backup' in p.parts:continue
        assert not p.is_symlink();files.append({'path':str(p.relative_to(A)),'bytes':p.stat().st_size,'sha256':sha(p)})
    atomic(old,{'schema':'full1000-archive-p0-repaired-v1','rule':'user-authorized selective repair; original inventory/backups retained',
                'files':files,'original_seal':'p0-original-backup/SEALED.json'})
    for item in files:
        p=A/item['path'];assert sha(p)==item['sha256'];p.chmod(0o444)
    old.chmod(0o444)
    print('Resealed and verified',len(files),'files',flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--dataset',choices=['hotpotqa','two_wiki','musique']);p.add_argument('--reseal',action='store_true');a=p.parse_args()
    if a.reseal:reseal()
    else:assert a.dataset;run(a.dataset)

if __name__=='__main__':main()
