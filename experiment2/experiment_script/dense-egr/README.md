# Script-v1: 已封存三数据集1000题实验脚本归档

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

当前Native10/Matched新增QA由matched_native_qa.py执行，仅包含native10/native-matched两个条件；复用Top20和封存DCS逐题K，不重跑Native5/DCS。运行版本941475e，source身份见PROVENANCE.json。SF1尚未评分，相关裁判脚本不属于此批数据来源。SEALED.json只保护本目录，与结果根seal相互独立。

用户授权解除封存后合并当前QA脚本到顶层，再统一重封存；原extensions/native-controls-v2目录已移除。
