"""Validation-only recall-constrained checkpoint selection. No test Gold input."""
import json
from pathlib import Path
import numpy as np
import torch
from safetensors.torch import load_file
from sklearn.metrics import f1_score,roc_auc_score


def select_all(model, tokenizer, rows, loader, output_root, device, policy):
    output_root=Path(output_root);reports=[]
    groups={ds:np.array([r['dataset']==ds for r in rows]) for ds in ('hotpotqa','two_wiki','musique')}
    groups.update({f'musique_{h}hop':np.array([r['dataset']=='musique' and int(r.get('hop',0))==h for r in rows]) for h in (2,3,4)})
    labels=np.array([r['label'] for r in rows]);positive=labels==1;negative=labels==0
    assert all((mask&positive).sum()>0 for mask in groups.values())
    for path in sorted(output_root.glob('checkpoint-step-*')):
        model.load_state_dict(load_file(str(path/'model.safetensors')));model.eval();probabilities=[]
        with torch.no_grad():
            for batch in loader:
                inputs={k:v.to(device) for k,v in batch.items() if k!='labels'}
                probabilities.extend(torch.softmax(model(**inputs).logits,dim=-1)[:,1].cpu().tolist())
        probs=np.array(probabilities);assert len(probs)==len(rows)
        feasible=[]
        # Predeclared validation scan; 0 means retain-all, a feasible honest fallback.
        for threshold in np.arange(0.,1.,.001):
            keep=probs>=threshold;recall=float(keep[positive].mean())
            if recall<policy['overall_positive_recall']:continue
            recalls={name:float(keep[mask&positive].mean()) for name,mask in groups.items()}
            if min(recalls.values())<policy['minimum_group_positive_recall']:continue
            feasible.append((float((~keep[negative]).mean()),float(threshold),recall,recalls))
        deletion,tau,recall,recalls=max(feasible,key=lambda v:(v[0],v[1]))
        report={'checkpoint':str(path.resolve()),'step':int(path.name.rsplit('-',1)[1]),'threshold':tau,'positive_recall':recall,'group_positive_recall':recalls,'weak_negative_deletion_rate':deletion,'f1':float(f1_score(labels,probs>=tau)),'auroc':float(roc_auc_score(labels,probs)),'n':len(rows),'criteria_met':True}
        reports.append(report);print('CHECKPOINT_SELECTION '+json.dumps(report),flush=True)
    if not reports:raise ValueError('No saved step checkpoint to select')
    # Never prefer an unsafe checkpoint solely on F1. Equal deletion: more recall then AUROC.
    best=max(reports,key=lambda x:(x['weak_negative_deletion_rate'],x['positive_recall'],x['auroc'],-x['step']))
    model.load_state_dict(load_file(str(Path(best['checkpoint'])/'model.safetensors')))
    model.save_pretrained(output_root/'best');tokenizer.save_pretrained(output_root/'best')
    result={'status':'complete','policy':policy,'selection_dataset':'validation only; same validation used for checkpoint and threshold selection (not independent test estimate)','selected':best,'all_checkpoints':reports,'promoted_for_runtime':False,'quality_claim':'meets validation recall constraints only; downstream quality not yet verified'}
    (output_root/'checkpoint-selection.json').write_text(json.dumps(result,indent=2));return result
