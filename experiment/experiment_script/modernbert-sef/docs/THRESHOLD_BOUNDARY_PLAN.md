# 高阈值敏感性边界（描述性，不选参）

rollback_baseline: ba318d32f32d3f310b57ce0c6927dc015b8e0223
candidate_id: SEF-descriptive-boundary-01
selection: hold（仅实验基础设施，不提升为新正式参数）

用户要求Dense/Random继续增大阈值，直到F1相对tau0下降2%。执行解释：每数据集/模型分别F1(tau)<=.98*F1(0)，不是下降2个百分点。tau0沿用同family已完成1000题、同候选与完整QA协议，不重采样/不另选好答案。曲线可能非单调，报告首次观测越界及相邻网格区间，不宣称全局最优/数学极限。各组独立停止；若原网格已越界，不额外高阈值调用。

新网格：Dense [.06,.1,.2,.4,.6,.8,.9,.95,.98,.99,.995,.999,1.0]；Random [.9,.95,.98,.99,.995,.999,1.0]。这是最多60个新1000题条件，即最多60000初次QA条件（不是必须全跑）；每新请求最多一次受限格式恢复；相同完整payload复用，实际调用更少。全部loopback Qwen/温度0/max2000/thinkingfalse两旗标。原每题20个ModernBERT分数直接缓存只读复用，无新SEF调用、无模型权重加载、无检索或索引更新。既有空选择top1 fallback不变：阈值到1可能仍有答案能力，若没跌2%标threshold_domain_exhausted_without_2pct_drop，禁止无限增大tau或改为无上下文。

同三数据集1000 canonical题，用户此前已授权本替换任务余下实验直接full，human_authorized_gate_skip1/10/100适用本扩展；保留原24k完整输出，不修改旧contract/script/summary。新结果owner experiment/experiment_results/sef-threshold-boundary-01；源47队列+45 worker独立副本。只在原24k全完成并验证score/item fingerprint后开始，串行数据集。Gold在单个1000题条件生成完后离线计算，用聚合F1仅决定是否继续预声明网格，不进入单题生成或正式参数选择。

后续15000队列46仍等待，改为原24k检查完成后再等边界扩展all_boundary_groups_complete；边界失败则后续blocked。更新等待进程只重启空闲的46，当前43/44不触碰；没有已生成followup题。原45只写过preflight contract，脚本hash变更前保留为contract.pre-boundary-preflight.json（无推理结果，不混run）。修正45中QA evaluator名称为与43一致的calculate_metric_scores，否则旧45会在QA后失败；此修正不改QA结果语义。

预检：静态编译、cached-score选择/bounds与2%相对规则单元检查、Dense/Random和三数据集无调用plan检查（已完成scores允许先做H）；独立结果owner、候选index/source/hash、1000 IDs和请求费用保留。原scripts保留修复前副本。统一最终离线审计仍待完成。正式tau Dense.009/Random.2固定，S07 DCD曲线不增加，无论文自动改写。
