"""Repair only mismatched DCS/Matched pairs using frozen Native20 + original Dense selection.
Old sealed originals remain immutable; corrected result roots exclude superseded IDs.
"""
import argparse,json,hashlib,time,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from common import OUTPUT,atomic
from native_cache import load,decode

def main():
 p=argparse.ArgumentParser();p.add_argument('--dataset',choices=['hotpotqa','musique'],required=True);a=p.parse_args();ds=a.dataset
 A=Path('experiment/sealed/full1000-three-datasets-v1');cfg=json.loads((OUTPUT/'native-matched-v1/configs'/(ds+'.json')).read_text());audit=json.loads((OUTPUT/'native-prefix-audit'/(ds+'.json')).read_text());bad={x['id'] for x in audit['items']};assert len(bad)=={'hotpotqa':67,'musique':90}[ds]
 out=OUTPUT/'native-prefix-repair-v1'/ds;out.mkdir(parents=True,exist_ok=True)
 oldd={json.loads(p.read_text())['id']:p for p in (A/ds/'runs/dense/items').glob('*.json')};oldm={p.stem:p for p in (A/'native-controls-v2'/ds/'full/native-matched/items').glob('*.json')};assert set(oldd)==set(oldm)
 # One read-only passage map, not an extra RAG owner.
 import pyarrow.parquet as pq
 table=pq.read_table(Path(cfg['index_root'])/'chunk_embeddings/vdb_chunk.parquet',columns=['hash_id','content']);texts=dict(zip(table['hash_id'].to_pylist(),table['content'].to_pylist()));del table
 from factory import create
 from budget import BudgetedLLM
 from hipporag.utils.misc_utils import QuerySolution,compute_mdhash_id
 rag,_=create(cfg=cfg,switches={'dense_enabled':False,'egr_enabled':False},output_root=str(out));guard=BudgetedLLM(rag.qa_llm,2*len(bad));rag.qa_llm=guard;caches=load(cfg)
 # Copy compatible pairs byte-for-byte; no model calls for these records.
 for i in set(oldd)-bad:
  for arm,src in [('dcs',oldd[i]),('native-matched',oldm[i])]:
   dest=out/arm/'items'/(i+'.json');dest.parent.mkdir(parents=True,exist_ok=True)
   if not dest.exists():shutil.copy2(src,dest)
   assert dest.read_bytes()==src.read_bytes()
 atomic(out/'repair-design.json',{'dataset':ds,'reused':1000-len(bad),'repair_ids':sorted(bad),'planned_qa_calls':2*len(bad),'method':'freeze cached Native20; retain original selected Dense extras; stable dedup; regenerate DCS and same-K Native-Matched','superseded_records':'excluded from corrected version; originals retained in old immutable seal'})
 def one(i):
  old=json.loads(oldd[i].read_text());row={'id':i,'question':old['question']};sol=decode(caches[i],cfg,row,20);assert sol is not None
  extras=[texts[k] for k in old['initial_context_ids'][5:]];dcs=list(dict.fromkeys(sol.docs[:5]+extras));k=len(dcs);assert 5<=k<=10
  snap={'id':i,'question':row['question'],'native20':sol.docs,'dcs':dcs,'matched_k':k,'old_dcs_sha256':hashlib.sha256(oldd[i].read_bytes()).hexdigest()};atomic(out/'snapshots'/(i+'.json'),snap)
  for arm,docs in [('dcs',dcs),('native-matched',sol.docs[:k])]:
   dest=out/arm/'items'/(i+'.json')
   if dest.exists():continue
   start=time.monotonic();ans,raw,meta=rag._native_qa([QuerySolution(question=row['question'],docs=docs)]);ids=[compute_mdhash_id(t,prefix='chunk-') for t in docs]
   atomic(dest,{'id':i,'question':row['question'],'answer':ans[0].answer,'raw':raw[0],'metadata':meta[0],'initial_context_ids':ids,'context_ids':ids,'context_k':len(ids),'elapsed_seconds':time.monotonic()-start,'repaired':True,'gold_exposed':False,'native_prefix_ids':[compute_mdhash_id(t,prefix='chunk-') for t in sol.docs[:5]]})
 try:
  with ThreadPoolExecutor(10) as pool:list(pool.map(one,sorted(bad)))
  for arm in ['dcs','native-matched']:assert len(list((out/arm/'items').glob('*.json')))==1000
  atomic(out/'manifest.json',{'status':'complete','dataset':ds,'reused_per_arm':1000-len(bad),'repaired_per_arm':len(bad),'qa_usage':guard.report(),'workers':10,'gold_exposed':False})
 finally:
  if hasattr(rag,'close'):rag.close()
if __name__=='__main__':main()
