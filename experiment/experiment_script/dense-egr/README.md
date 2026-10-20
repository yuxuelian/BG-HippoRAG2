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

## 三数据集控制与敏感性

`run_controls_all.sh [datasets...]` 对每个数据集依次执行 full-chain、egr-no-retrieval 以及 k=1/k=5/n+1/n+3 四个预算变体（先 smoke-1 再 smoke-100，遇失败即停）。HotpotQA 于 ctl-v1/sens-*-v1 完成；2Wiki 与 MuSiQue 使用同名 run-id 下的克隆 manifest，与主实验共用同一封存索引、生成与评分配置。论文中的控制表与敏感性表据此按数据集并列，不对任何单一数据集单列。

## 索引构建与构建成本（10_build_index_cost.py）

原实验的构建脚本位于HippoRAG工作树：`experiment/experiment_script/run_native_hipporag.py`（构建主体）＋`seal_hipporag_index.py`（封存/校验）＋`build_all_hipporag_indexes.sh`（三数据集串行调度）＋`hipporag_config.yaml`（模型与参数）。其流程是：读入数据集`contexts`，按`blake2b(dataset‖title‖text,16)`去重成语料并写`runtime_queries.jsonl`与`experiment_index_manifest.json`，随后`HippoRAG(cfg).index(docs)`完成OpenIE、三类向量化与图构建，最后写入`index_build_report.json`并封存。

原脚本的`index_build_report.json`里`elapsed_seconds`只包住那一次`rag.index(docs)`调用，且当OpenIE结果已在`llm_cache`中时会大量复用，因此不能作为端到端构建成本；本项目三个封存索引的`graph.pickle`时间戳相差不足4秒，正说明那次调用是复用式装配。所以论文当前不报构建耗时。

`10_build_index_cost.py`保留同一套语料构造、模型身份（新建索引用Qwen3.5-9B-AWQ-4bit做OpenIE、BGE-M3做嵌入、同义边k=2047/阈值0.8）与封存规则，并新增成本账本：

- 阶段计时：`rag_init`、`openie`、`openie_consolidate`、`embedding`、`graph`、`seal`，以及跨多次续跑累计的总墙钟时间；
- OpenIE：请求数、缓存命中数、计费请求数（未命中缓存）、错误数、逐句重试数、输入/输出token（来自身API usage，缺失即报错中止），以及逻辑token与计费token分列、逐块平均耗时、完成块数、`finish_reason=length`截断次数、预算升级次数；
- 嵌入：请求数、文本数、字符数、prompt token、活跃耗时、每秒文本数，并按 chunk/entity/fact 三个存储分列；
- 资源：进程峰值RSS、索引文件数与字节数、未归因时间（总墙钟减去LLM与嵌入活跃时间）；
- 检索冒烟：一题Gold-blind检索的返回数、题内去重数、是否全部命中语料、文档ID、分数与耗时；
- 封存：文件数、字节数、逐文件SHA-256校验与只读位校验结果。

断点恢复与小批量持久化（默认开启，重跑同一命令即可续跑）：

- OpenIE 按 `--openie-batch`（默认32块）分批，每批完成后原子发布为 `checkpoints/openie/part-NNNNNN.jsonl`（fsync+rename），崩溃最多丢一批；重启时读回全部已发布批次并只请求缺失块，绝不重跑已完成的块；
- 单句失败（JSON解析失败、`finish_reason=length`、HTTP错误）只重试该句，`--chunk-retries`（默认5）次并在每次重试时把该句的token预算翻倍至 `--ner-max-tokens-cap`/`--triple-max-tokens-cap`；仍失败则写 `checkpoints/failed_chunks.jsonl` 并以非零码退出，已完成批次保留，重跑只补该句；
- 实体/三元组做严格规范化：模型偶尔把NER输出成 `{"text":...}` 对象或把三元组输出成字典，脚本取文本值/对应键并记录 `chunks_coerced`，非法三元组丢弃，不因格式漂移丢掉整块；
- 向量化按 `--embed-persist`（默认4096条）分批写 parquet，实体/事实嵌入与 chunk 嵌入都可续跑；
- `checkpoints/state.json` 记录 `openie_complete`/`embeddings_complete`/`graph_complete`，已完成的阶段在续跑时直接跳过（崩溃在图构建阶段时不会重跑OpenIE或嵌入）；
- `checkpoints/cost_ledger.json` 每批落盘一次，跨进程累计成本，不会因重启丢失。

调用方式：

```bash
# 三数据集串行、单进程10线程、自动断点恢复、冒烟通过后封存
bash run_index_build_queue.sh
# 单数据集（等价命令）
PYTHONPATH=src python 10_build_index_cost.py --dataset hotpotqa \
    --index-root experiment/shared/02_indexs --openie-workers 10
```

`--preflight` 只打印计划；目标目录默认 `experiment/shared/02_indexs/<dataset>`（历史封存根 `02_indexs_bak` 只作为嵌入身份参考，脚本拒绝写入）。构建完成后脚本用**新的只读HippoRAG实例**做一题检索冒烟（默认取 runtime 第一题、Top-5），只有返回5段唯一且全部属于语料才写 `SEALED.json`（逐文件SHA-256清单+只读权限），随后再做一次**封存后只读检索复核**，两次结果分别写入 `checkpoints/smoke_retrieval.json` 与报告目录的 `sealed_retrieval_check.json`。

新建索引默认使用`Qwen3.5-9B-AWQ-4bit`、`http://127.0.0.1:9999/v1`、`response_format={"type":"json_object"}`、关闭thinking；旧封存索引的OpenIE生产者是Gemma，新的Qwen索引是不同身份，不得直接与旧结果混用。重跑前应验证服务`/v1/models`并记录新索引及完整配置。

报告输出到`experiment/experiment_results/dense-egr/index-build/<run-id>/<dataset>/build_cost.json`，包含成本账本、阶段耗时、冒烟与封存证据；构建日志写入 `index-build/logs/<dataset>.log`。

## 冻结同证据 Native/EGR 对照

`same_evidence.py snapshot` 已从 V4 Native5 的三数据集Smoke-100结果生成Gold-blind的五段快照；每项校验问题ID/顺序、baseline manifest、封存索引、模型、初始五段及段落ID--原文哈希。`same_evidence.py run` 不重新跑初始检索或Native QA，复用同一Native答案和Top-5；仅门控路由题调用EGR修复。先`smoke-1`，再将其manifest作为`--startup`运行`smoke-100`。`score_same_evidence.py`在全部运行结束后读取Gold，输出EM、Token-F1、胜平负、bootstrap区间、路由和增量用量。

现有 `same-evidence/run-v1/` 三数据集均100/100完成、usage errors=0；结果见`docs/same-evidence-100-results.md`。该对照固定的是**初始**Top-5和Native答案，桥接检索会改变EGR最终证据，不能解释为纯生成重写。普通四臂V4分别独立检索，不能将其差异归因于同一证据上的生成。

`audit_control_compat.py` 在不调用模型的情况下审计三数据集控制/敏感性18臂；`full_reuse.py` 创建1000题`id/question`投影、拒绝前100前缀/配置漂移，并测试成功100项物理复制与SHA-256。`score_generic.py --count N`允许完整运行完成后评分；实际full仍须新的明确批准，当前未启动。

## 冻结起点消融、成本插桩与统一分解（2026-10-19）

- `instrument.py`：只计时不改变控制流，包装 `rag.retrieve`、`dense_passage_retrieval`、`passage_reranker.rerank`、embedding `encode/batch_encode`、`qa_llm.infer`；`runtime.py` 在 `DEGR_INSTRUMENT=1` 时启用，逐题写 `cost` 与 `final_k`，运行末写 `cost_totals`。
- `frozen_controls.py`：全部从审计过的 Native 答案＋Top-5 快照起步，提供 `egr`、`egr-no-retrieval`、`egr-no-verifier`、`always-repair`、`bridgegate`（Native5+DCS5）五个臂；不重跑初始检索与原生 QA，先 smoke-1 再 smoke-100。
- `run_frozen_queue.sh`：3 数据集 × 4 个新臂，跳过已 `complete` 的臂，未完成目录会重跑。
- `run_cost_queue.sh`：`DEGR_INSTRUMENT=1` 下重跑 Native5/DCS/EGR/BridgeGate 四臂用于成本表。
- `redecompose.py`：用 `decomposition_prompt.py` 的单一模板统一分解，默认模型 `deepseek-v4.1-flash-1017`；非 loopback 且新增题数 >20 时必须显式 `--approve-calls N`，并逐题缓存 request/response 与 SHA-256。
- `aggregate_frozen_cost.py`：只读聚合，输出冻结消融与插桩成本两张表的行值。

注意：`same-evidence/frozen-*` 的 `manifest.json` 才是运行清单（`runtime.py` 用的是 `run-manifest.json`）。
