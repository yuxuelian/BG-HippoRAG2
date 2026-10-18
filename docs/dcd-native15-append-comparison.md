# Native15 + Dense5 纯追加比较

- 授权：用户“进行一次实验比较”；不授权 full。
- 回滚基线：85c1934。只增独立脚本，不改正在运行的其他实验。
- 假设：Native15 原样保留、按 chunk ID 稳定去重后追加 Dense5，相对 Native15 全集合证据覆盖必不下降；答案质量不假设单调。
- 范围：HotpotQA canonical 前1题启动、前100题审计；三个 arm 串行，各10 workers；不跑 smoke10。
- Arms：Native15（匹配 H0）、Native15∪Dense5、Native20。SEF/DSRR 全关，无条件追加，无 Gold 路由，无上下文裁剪。
- 三 arm 共303次本机 QA 请求上限，无自动重试；tokenizer 请求另计。实际 Qwen3.5-9B-AWQ-4bit 服务身份预检，temperature0、thinking=false、输出2000、输入8000。
- 冻结输入：ABL02 runtime-projections-v3/hotpotqa-100.jsonl（manifest及文件哈希记录）；同 sealed index text parquet 仅读 hash_id/content，无权重/向量/图加载。不重新召回、不使用其他数据集。
- 输入排名是历史冻结 Native/Dense 候选，因此只主张 snapshot replay 效果；不报告端到端效率。与原条件式 Native20 实验不混算。
- 运行与 Gold 评价为不同命令/进程；runtime closed 后才能离线评价，证据只用于事后评分。
- 新比较键（Native15、无条件追加、固定提示词）没有已注册匹配 H0，因此本次创建唯一 Native15 baseline snapshot；后续相同键仅读复用，不重复创建。
- 结果 owner：experiment/experiment_results/dcd-native15-append-20261018-v1/；执行源码复制入 owner/scripts，并核验源码哈希。
- 指标：EM/F1、全集合ER/FCR、Recall1/2/5、coverage5/full5、实际 calls/tokens/context/耗时、逐题win/tie/loss、答案变化及请求路径。保留真实 prompt/上下文供退化审计。
- Native15 前缀保留及 ER 不下降为硬不变量；服务、协议、usage、budget错误停止，不丢题、不换题、不静默改配置。
- smoke100 后交人工审计，未经新批准不扩大 full。当前 selection=hold，尚无收益结论。

## v2 引用传输修复

- rollback=ce84501；v1 smoke1通过，smoke100 Native15收到36响应/35成功后停止，其余两arms未运行。模型将一条32位chunk hash少抄末尾c，严格校验拒绝，未评价Gold。
- v1输出保留，状态protocol_failure，不作为质量比较。v2仅将提示词引用ID映射到P1/P2短别名并严格反向映射，不模糊匹配、不更改排序、文本、样本或QA预算。所有arm一致采用新引用契约，输出独立v2，重新smoke1/100，不复用v1答案。新一轮最多303本机QA调用、无自动重试。

## 已完成 smoke100（v2）

runtime freeze=5932545；offline-only float序列化修复=8e2a690，不改runtime答案；三arm各100/100、0failed/duplicate，10实际peak workers，runtime wall164.11s；评分在runtime结束后的独立进程。结果绝对根/home/kaibo/DCF-RAG/DCF-RAG/experiment/experiment_results/dcd-native15-append-20261018-v2/smoke-100/offline-metrics.json。

| arm | EM% | F1% | 全集ER% | FCR% | 平均K | 平均输入token | 总token |
|---|---:|---:|---:|---:|---:|---:|---:|
| Native15 |48|64.0851|95|91|15|2702.77|272331|
| Native15∪Dense5 |49|64.6770|95.5|92|15.76|2829.41|285042|
| Native20 |48|64.1720|95|91|20|3629.47|365049|

纯追加相对Native15：F1 +0.5918pp，EM+1pp；逐题F1胜/平/负2/96/2。固定seed42配对bootstrap10000，95% CI [-0.8133,+2.4242]pp，不显著、不主张稳定质量提升。相对Native20：F1+0.5050pp，6/90/4，CI[-2.5043,+3.3714]pp。

全部100题Native15原始前缀完整、ER无下降。49题无新增段落，30题新增1、17题新增2、4题新增3，共76新增；Dense与Native15高度重叠。唯一ER增加题5ae1ee6d5542997283cd22fd由.5→1，FCR0→1，但原来答案已正确，追加后答案不变，不能把当前F1收益归因为补全gold证据。

两道负F1题：5a7eb9f355429934daa2fc53 Harrison County→Harrison（-0.3）；5ac25fa955429951e9e6858c 核心活动答案被扩成完整句（-.13846）。二者ER均1→1，前缀与证据无丢失；观察为答案表述粒度/冗长度变化，非召回集合退化，不以Gold调prompt。全部changed_items带原请求路径、真实上下文ID及before/after metrics，实际文本在请求文件可复核。

Recall1/2/5与coverage5三组相同：41.5/72.5/87.5%，full5=76%；因为新增位于Native15之后，不应期待Top5指标提高。

本次v2初始smoke3调用+smoke100的300调用=303，总smoke100 token922422；失败v1另39调用，不混入有效对照资源。纯追加平均输入成本较Native15+4.69%，较Native20-22.04%；这只是冻结候选QA回放，不是端到端速度结论。

selection=hold：证据集合单调性验证通过，答案收益点估计小、CI跨零；无Gold-based修复/参数调整；未授权full，不继续扩大。保留其他会话task_plan/progress/findings/.pi修改不触碰。

## Dense 定义来源核验

用户要求核实是否严格遵循“独立向量Top30→Reranker→Top5”，不符合则修正重跑。离线审计100题全部通过，无新模型请求。脚本audit_dcd_dense_definition.py，输出owner根dense-definition-audit.json。

证据链：历史源码f6dd6ef:experiment/experiment_script/dcfrag/run_end_to_end_full.py，直接dense_passage_retrieval(question)→取dense_candidate_top_k→仅以这30条文本调用passage_reranker→保存dense_rerank_top10；配置dcd-all.yaml明确dense_candidate_top_k30/dense_final_top_k10；build_runtime_projection.py取该排序前5；v2 compare脚本与Native15稳定合并，没有按Native预过滤Dense池。

100/100：同问题、30唯一候选、30向量分数降序、10唯一重排结果且属于原30候选、bge-reranker-v2-m3 HTTP200、实际projection Dense5严格等于rerank10前5。424/500与Native15重叠再次复核成立，非误把Native分支当Dense。

结论：符合用户的检索语义，无修正依据、不重跑同一300次QA。实现细节是历史服务请求返回Top10后取排序前5，而非top_n=5请求；同一候选集点式重排的前5语义一致。证据限制：未保留历史原始HTTP排名响应，不能声称重新独立生成过Dense排名或验过历史服务内部实现；不把源码/逐题日志说成live复现。此前“Dense Top5可能不符合定义”的疑虑已核实消除，84.8%高重叠不是分支混用证据。
