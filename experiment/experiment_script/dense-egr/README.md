# Dense/EGR实验

编号01注册设计、02预检、03主比较、04消融、05候选覆盖、06充分性分层、07EGR推理控制、08敏感性、09成本统计。共享数据/索引只读experiment/shared；一切输出experiment/experiment_results/dense-egr。主比较三数据集、消融HotpotQA-only。

## 已实现工具

- `python 01_register_design.py --write-plan` 写design/experiment-plan.json。
- `python 02_preflight.py --runtime runtime.jsonl` 验id/question、唯一ID和顺序哈希。
- `python 06_sufficiency_analysis.py --predictions prediction.jsonl --gold gold.jsonl` 离线划分完整与缺失、missing→complete，不让Gold影响QA。预测字段id/initial_context_ids/context_ids；Gold为id/gold_context_ids。
- `python paired_statistics.py --baseline scores.json --candidate scores.json --name NAME` 同题语义分数id→score，bootstrap10000/seed42、胜平负与95%CI。必须先共同排除Gold冲突。
- `PYTHONPATH=src python runtime.py --manifest SITE.json --arm egr --stage smoke-1 --run-id NAME` 真正通过当前src运行，不导入历史算法；factory.py:create提供只读HippoRAG加载与索引库存hash验证。runtime question-only、单索引单实例10worker，固定prefix1→100→approval full、完整100结果copy/hash复用，拒绝覆盖。

03–05/07–09编号入口无参数输出设计合同；加`--records finalized.jsonl --name NAME`真正执行对应离线表格分析，输入每行dataset/condition/id/em/semantic_score/gold_context_ids/initial_context_ids/context_ids，用量可加prompt_tokens/completion_tokens/calls/elapsed_seconds/routed。具体QA用runtime.py四主arm及两个控制arm执行；它们不是自动跑全量的快捷键。不以外部IRCoT作为比较方法；EGR只借鉴按需补检索思想，底层检索保持HippoRAG。runtime另支持`--arm egr-no-retrieval`与`--arm full-chain`。前者对合法need_retrieval响应显式记录为unresolved并进入最终校验，不新增证据；后者强制门控接管。两者为实验进程级控制，不能同时运行不同条件。预算变化是独立候选，manifest中bridge_top_k=1/3/5与budget_offset=1/2/3控制实验构造参数，默认仍3/n+2；每值必须独立冻结并通过门控，不能只改标签。

## SITE.json合同

显式填写dataset(hotpotqa/two_wiki/musique)、runtime绝对路径、factory为factory:create、index_root、index_manifest、index_manifest_sha256、source_commit、model_identity、endpoint(仅loopback)、prompt_hash、config_hash、comparability_key、baseline_snapshot、call_bound、retrieval_call_bound、base_config、subqueries。base_config是BaseConfig真实字段、read_only_index=true，qa_top_k=5，其他身份/预算与冻结配置一致。subqueries为question→question-only分解列表。索引manifest为dataset与files(relativepath→sha256)，使用已有共享索引验证库存，不构建或修改索引。密钥使用环境，不能写此文件。该格式需要从共享已封存库存生成适配manifest，而非假装自动识别所有历史格式。

运行器BudgetedLLM在每次QA及事实过滤infer前预留调用预算并检查实际usage，失败关闭。运行前仍需独立审核服务内部重试与外部embedding/reranker用量、baseline完整comparability-key、全量批准的签名/来源及索引filesystem权限。runtime中的factory evidence不能代替独立审计。脚本不会主动启动模型，此任务模型/裁判调用0。正式使用前要完成站点配置与1题启动审计，不能声称现已跑通真实服务。

## 实验设计

主比较保留HippoRAG2/CatRAG/PropRAG，新增Dense+EGR。四组消融独立Dense/EGR开关，Native/EGR-only逐题同Top5，Dense组Native5+rerank5去重。候选Native等数量对照验证新增独有段落与FCR。充分子集EM/语义/错答率检验小模型利用；缺失子集missing→complete与转移答对检验桥接。全题整链和EGR无补检索用于分离门控、链式推理和桥接补检索的贡献。成本列QA/整链/校验/恢复真实usage，裁判单列。表中新值全--，占位不是实验成绩。

`matrix.py --name NAME`生成不执行模型的明确队列；矩阵不包含IRCoT条件。敏感性每值需独立冻结candidate；Dense保留数可由base_config的qa_dense_top_k设置，桥接Top-k/轮数已通过实验适配器参数化，默认3/n+2的900题回放完全保持；每个不同预算仍须单独候选和实验门控。

当前原工程中的同名目录为同步入口副本。真正在线执行请使用`/home/kaibo/DCF-RAG/jcr-dense-only`的Dense/EGR源码与PYTHONPATH=src；原工程历史源码入口会明确拒绝，以免误测。论文共享数据绝对路径从原工程experiment/shared引用，不复制数据或索引。

## Smoke-100 实测状态（2026-10-19）

已完成：3数据集×{Native5,Dense,EGR,Dense+EGR}=12臂、HotpotQA控制{全题整链,EGR无补检索}2臂、HotpotQA预算敏感性{k=1,k=5,n+1,n+3}4臂，均100/100、0失败，进程内QA/事实过滤调用均受预算约束且记录实际token。评分脚本`score_smoke.py`（EM/Token-F1/E-R/FCR/分层）、`coverage_probe.py`（Native@10等数量对照）、`aggregate_paper.py`（配对bootstrap）与`analysis.py`（表格聚合）均已在该数据上运行通过。结果见`docs/dense-egr-smoke100-results.md`；论文由`review/dense-egr-smoke100/build_paper.py`从这些冻结产物直接生成。

`run_queue.py`按数据集串行执行四条件，`run_controls.sh`执行控制与敏感性；两者遇到失败即停止。`clone_manifest.py`克隆已冻结manifest并只修改预算旋钮，保留基线可比键与src树哈希。
