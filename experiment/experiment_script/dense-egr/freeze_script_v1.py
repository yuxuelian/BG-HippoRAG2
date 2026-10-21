"""Freeze relevant scripts and audit provenance without changing result seals."""
from pathlib import Path
import subprocess,hashlib,json,shutil,datetime
S=Path('experiment/experiment_script/dense-egr');T=Path('experiment/sealed/script-v1');assert not T.exists();T.mkdir(parents=True)
groups={
 '主实验和控制':['runtime.py','factory.py','budget.py','common.py','controls.py','instrument.py','run_fresh_full.sh','run_musique_deepseek_full.sh'],
 '参数敏感性':['clone_manifest.py','run_fresh_supplement.sh','run_deepseek_supplement.sh'],
 '冻结起点配对':['same_evidence.py','score_same_evidence.py'],
 '覆盖和缓存':['coverage_probe.py','native_cache.py','cache_native_initial.py','run_native_top20_queue.sh'],
 '离线评分及指标汇总':['score_generic.py','score_smoke.py','aggregate_fresh_full.py','paired_statistics.py','analysis.py'],
 '封存和论文回填':['collect_seal_full1000.py','refill_sealed_paper.py','group_paper_tables.py','backfill_musique_full.py'],
 '配置和输入准备':['make_site_manifest.py','prepare_smoke100.py','plan_fresh_full.py'],
 '索引构建来源（索引不在结果封存内）':['10_build_index_cost.py','run_index_build_queue.sh']}
paths=sorted({s for g in groups.values() for s in g});head=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip();statuses={}
for name in paths:
 p=S/name;shutil.copy2(p,T/name);statuses[name]=subprocess.check_output(['git','status','--porcelain','--',str(p)],text=True).strip() or 'clean tracked'
# Preserve actual git objects for historical review, without asserting these are runtime files.
commits=['94b966b','b90c1b4','fff0f4b','411c512','b31fb4a','9548f1c','563c415','23275f3','17b39f9','6466e63','814fb61','58534c3','b295508']
for rev in commits:
 dest=T/'git-history'/rev;dest.mkdir(parents=True)
 for name in paths:
  proc=subprocess.run(['git','show',rev+':'+str(S/name)],capture_output=True)
  if proc.returncode==0:(dest/name).write_bytes(proc.stdout)
(T/'PROVENANCE.json').write_text(json.dumps({'captured_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'head':head,'groups':groups,'working_tree_status':statuses,'excluded':['matched_native_qa.py (ongoing Native10/Matched)','SF1 tools (not used for these blank SF1 results)','legacy smoke/control queues not used for final artifacts','__pycache__'],'warning':'Current snapshot is archival, not proof of exact historical runtime script bytes. Git-history are committed versions for review; manifests source_commit often identifies src rather than executed experiment scripts.'},ensure_ascii=False,indent=2))
(T/'README.md').write_text('''# Script-v1: 已封存三数据集1000题实验脚本归档

## 结果→脚本

|结果|实际调用链/来源|
|---|---|
|HotpotQA六主/控制条件|run_fresh_full.sh → runtime.py → factory.py；budget/controls/instrument|
|MuSiQue、2Wiki六主/控制条件|run_musique_deepseek_full.sh [dataset] → runtime.py|
|HotpotQA四敏感性条件|run_fresh_supplement.sh → runtime.py（克隆预算配置）|
|MuSiQue、2Wiki四敏感性条件|run_deepseek_supplement.sh → runtime.py|
|冻结起点配对|same_evidence.py snapshot/run；MuSiQue中途切换10线程resume，2Wiki默认10线程|
|Native10覆盖（非当前QA新增实验）|coverage_probe.py；MuSiQue先真实检索检查点、后Top20缓存续跑|
|三库Top20缓存|run_native_top20_queue.sh → cache_native_initial.py/native_cache.py|
|各臂EM/F1/E-R/FCR|score_generic.py；旧100题评分为score_smoke.py，不是本批正式全量结果|
|配对胜平负、分层、CI|score_same_evidence.py；10000 bootstrap，seed42|
|Gate/校验器/成本及五表聚合|aggregate_fresh_full.py（Hotpot）；backfill_musique_full.py（MuSiQue）；collect_seal_full1000.py（三库最终逐题重算）|
|结果迁移与seal|collect_seal_full1000.py → full1000-three-datasets-v1/{dataset}及tables.json/SEALED.json|
|论文回填与表头|refill_sealed_paper.py → group_paper_tables.py；部分后续布局与说明为人工修改|
|问题分解|Hotpot:plan_fresh_full.py；另外两库直接复制历史DeepSeek JSONL，加载factory.IdBoundPlans，不重新分解|

## 冻结边界
顶层为当前相关脚本副本，git-history/为已提交历史版本。二者不能自动等同于历史进程实际加载的字节。运行清单中source_commit常只对应生产src树身份；后续脚本有修复/缓存/并发改动，具体限制见PROVENANCE.json。这里只冻结实验脚本，不冻结模型、数据、索引或凭证。外部CatRAG/PropRAG基线并非此目录脚本运行，不能冒充在此归档完整复现。

当前Native10/Matched新增QA脚本不包含在此版本中。SF1尚未评分，相关裁判脚本不属于此批数据来源。SEALED.json只保护本目录，与结果根seal相互独立。
''')
files=[]
for p in sorted(T.rglob('*')):
 if p.is_file():files.append({'path':str(p.relative_to(T)),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
(T/'SEALED.json').write_text(json.dumps({'schema':'script-archive-v1','rule':'immutable; no writes in place','files':files},indent=2))
for p in T.rglob('*'):p.chmod(0o555 if p.is_dir() else 0o444)
T.chmod(0o555)
for e in files:
 p=T/e['path'];assert hashlib.sha256(p.read_bytes()).hexdigest()==e['sha256'] and p.stat().st_mode&0o222==0
print('sealed',len(paths),'current scripts and',len(files),'total files at',T.resolve())
