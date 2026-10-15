# 更换Dense/Random SEF后需要重新执行的实验范围

## 0. 核对范围与结论

依据当前 `/home/kaibo/DCF-RAG/manuscript-zh.tex` 全文（8表）和本目录全部编号入口及依赖。源码基线36316d20a987c792638e88e1abd95816f5accd68。仅形成计划，不启动实验、不改论文数字、不覆盖原结果。

结论：不能执行本目录全部脚本。只重做SEF导致输出变化的条件及其离线统计；不重建索引，不重跑DCD候选/窗口/配额/旁路实验，不跑时延，不重跑CatRAG/PropRAG。

Dense/Random等权ModernBERT训练已经完成；当前step1742、阈值.009/.569只是验证分类召回约束下的已验证起点。用户要求的QA质量/上下文压缩阈值选择尚未完成，这两个阈值不能未经QA开发评估直接宣布最终最优。

## 1. 两种Dense不要混淆

- DCD Dense通道：BGE-M3稠密候选 + bge-reranker-v2-m3，属于固定候选生成，未改变。
- Dense-SEF：相似非gold负例训练的ModernBERT分类器，本次更换。
- Random-SEF：同正例/问题划分、随机非gold负例训练的ModernBERT分类器，本次更换。

不重跑DCD结构实验，不等于跳过固定DCD候选池上的SEF/完整系统验证。否则无法更新主表DCF-RAG、资源表、主要消融中的DCD+SEF以及stats。

## 2. 按论文8张表映射

| 当前表 | label | 处理 | 新增推理需求 |
|---|---|---|---|
| 1 SEF验证 | tab:sef-training | 用新训练验证概率重算/更新选模、阈值、末态诊断；不重新训练 | 无（概率文件齐全时） |
| 2 主比较 | tab:main | 只更新DCF-RAG行，来自固定DCD池+最终Dense-SEF的3组主结果 | 并入核心3组QA，不额外重复 |
| 3 DCD覆盖/来源 | tab:dcd | 不受SEF影响，固定候选的所有行/来源比例保留 | 无 |
| 4 SEF输入压缩 | tab:sef-resource | 更新Native20→Dense-SEF、DCD-All→Dense-SEF共6行，K/QA tokens/E-R/压缩率 | 从新过滤/QA直接汇总，无额外推理 |
| 5 11配置消融 | tab:budget-controls | 4种SEF策略与3种动态数量对照需更新；4种未过滤固定策略原则上保留 | 见下方逐行表 |
| 6 DCD参数 | tab:sensitivity | 不重做，原独立候选窗口/通道配额结果保留 | 无 |
| 7 SEF阈值 | tab:threshold-sensitivity | 换新模型重新计算score/不同tau选择/QA及差值；先独立dev选阈值，再冻结正式展示网格 | 每个不同最终上下文才需QA，可复用同payload合法响应 |
| 8 配对统计 | tab:stats | 新DCF-RAG vs保留NativeTop5逐题统计重算EM/F1/FCR delta/CI/McNemar/Wilcoxon/Holm | 无新模型调用 |

## 3. 主消融11行逐项

每行均涉及HotpotQA/2Wiki/MuSiQue各1000题；先按同一固定prefix门禁，不直接全量。

| 来源/最终策略 | 是否重做 | 原因 |
|---|---|---|
| Native Top5 | 保留，可比性先验 | 不经过SEF，不依赖SEF输出数量 |
| Native Top10 | 保留，可比性先验 | 同上 |
| Native Top-x_N(q) | 重新派生并QA | x_N由新Native20+Dense-SEF保留数量定义 |
| Native Top-x_D(q) | 重新派生并QA | x_D由新DCD+Dense-SEF保留数量定义 |
| Native20+Dense-SEF | 新评分、过滤、QA | 新分类器/新tau |
| Native20+Random-SEF | 新评分、过滤、QA | 新Random分类器/新tau |
| Native Top20 | 保留，可比性先验 | 未过滤参照 |
| DCD合并顺序Top-x_D(q) | 重新派生并QA | 固定DCD排序，但新x_D改变输入，不是重跑DCD算法 |
| DCD+Dense-SEF | 新评分、过滤、QA | 完整系统，也是主表DCF-RAG行 |
| DCD+Random-SEF | 新评分、过滤、QA | 同候选的负例训练策略对照 |
| DCD完整合并池/DCD-All | 保留，可比性先验 | 无SEF，新模型不会改变该集合 |

因此核心是12组新SEF过滤+QA（4策略×3集，12000问题条件），加9组动态数量控制QA（3策略×3集，最多9000）。正式单阈值核心最多21000 QA，不计开发/敏感性/重试/门禁；重复输入应通过实际ID、文本、顺序、system/user prompt、模型/预算/解析契约相同核验复用，而非机械重跑21000。

相同候选需分别只读调用Dense/Random，每个候选对只打一次新score，存连续概率。后续tau扫描重用这些新score，不重推理分类器；不同tau选择的完全相同最终context也无需重复QA。禁止重用旧BERT-SEF分数或将旧SEF答案不经payload核验当新结果。

## 4. 不需要重跑模型的离线部分

- EM/F1/E-R/FCR、AvgK、QA prompt token、context/token减少率。
- Dense vs Random成对差值/CI，以及额外token压缩，不因旧Random随机负例97.6%预设新Dense优于Random。
- 新动态数量对照的差值、CI、Wilcoxon/Holm；同段落数不等于同token，需要保留口径。
- 主表/摘要/结论/显著性表同步；不能保留旧『Hotpot/MuSiQue显著、2Wiki不显著』作为新模型预设结论。
- 实际候选gold误删率、完整链破坏、MuSiQue2/3/4hop（gold offline）。
- ModernBERT完整2048输入长度检查、长短分层误删。旧BERT512截断和2Wiki11.22%等不是新模型结果，若论文最终只报告ModernBERT应更新/移除，不写版本演变。
- 分类样本对负担：候选池没变时30重排、20 Native分类、DCD平均14.2/15.2/15.0可以保留；过滤后K及prompt必须重算。
- 训练数据规模/不同query数/模型最大长度/损失1:1/batch16×8/优化2532步全部改真实最终设置。论文训练表和训练方法目前仍是BERT512/weight2旧描述。

## 5. 不再运行/不必列入本轮

1. DCD原始窗口和配额：10/11/12/38及其run_dcd_sensitivity/score_dcd_sensitivity/replay_sensitivity_qa。
2. DCD候选来源/单通道/联合raw与reranked覆盖：06/analyze_dcd_candidates，结果保留，不运行重新检索；需要查验可只读已有数据。
3. 排序控制：13/run_candidate_processing_controls（RRF/BGE顺序等），现稿无对应实验主张，不新增。
4. 空集fallback算法比较：14/run_sef_fallback_control，当前仅固定top_probability_one，记录触发率即可，不跑另一个回退方案。
5. HTTP/端到端时延：15/16、benchmark_sef_runtime/benchmark_pipeline，不再运行。
6. CatRAG/PropRAG独立基线、索引/语料构建、v4再次训练、多seed等，本轮不做。
7. 权重1vs2模型/数据版本对照：用户已选等权ModernBERT，现稿不要求模型沿革对照，旧模型仅论文外记录。
8. Random-on-Dense负例交叉测试已完成25.57%，可作训练验证诊断，不重复；不将它当实际Native/DCD检索池EM/F1结果。

## 6. 脚本分类与可用程度

### A. 需要适配后使用的运行入口

- 25_filter_sef_model_control.py：给两模型评分固定Native20/DCD池，核心。必须修默认endpoint校验、owners、协议指纹/恢复、2048样本预审、service max_length身份。
- 21_run_budget_control.py → budget_control_runtime.py：新SEF过滤输入的QA、同池Top-xN/Top-xD；不能写已废弃organized或旧budget根。
- 35_run_native_matched_dcd_sef.py：Native@x_D，依赖新SEF数量，必须纳入不是DCD参数实验。
- 31_replay_sef_threshold_sensitivity.py：仅新score上的阈值/QA；tau目录必须精确表达.003/.009/.569，不能两位小数导致碰撞。
- modernbert_inference_service.py：两模型HTTP服务，max2048、batch4；长输入实测后固定合法处理规则，不静默截断。
- 01/run_end_to_end_full、03/run_2x2_acceptance、24/run_budget_acceptance、27/run_unique_random_full、33/run_threshold_full_dedup：是历史混合总控，**不能直接整队列运行**，会捎带不需要条件和旧阈值/路径；推荐以审计清单重建只运行必要SEF条件的队列。

### B. 离线汇总与审计

- 02/score_end_to_end_full，22_score_budget_control：评分新成功预测及上下文，输出数据集分母。
- 05/collect_2x2_metrics、23_summarize_budget_controls、26_summarize_sef_model_ablation、30_collect_unique_configurations：资源/主消融/Dense-Random；需取消旧固定arm数/1000目录绑定，根据新登记实际来源汇总。
- 07/analyze_sef_hops：误删/链破坏/hop，有新score后重算。
- 08/paired_statistics、36_paired_fair_context_stats、37_paired_stats_dcd_sef_vs_native_top5：新比较统计，不重生成答案。
- 09/audit_baseline_comparability：先确认旧无SEF参照是否可用，不是重跑基线。
- 32_collect_threshold_sensitivity、34_analyze_threshold_pareto：不能沿用.2默认行或默认F1相对回退2%；需按冻结新阈值/指标边界重建汇总，正式测试不可用于部署选参。
- 39_validation_threshold_curve：已完成，分类验证曲线可复用。
- 40_dev_threshold_smoke：独立dev QA试验尚未成功（502）；候选为人工构造的验证正负pair池，不是Native真实检索候选。可早期筛风险，**不够支持实际检索最优阈值**；需独立训练来源检索dev集合/固定Native20候选，再验证tau。

### C. 辅助而非独立实验

04/retry_failed_full、28_retry_truncated_answer、29_install_fallback_result、conditional_qa_recovery、truncation_fallback、runner_support、offline_analysis_common、qa_answer_protocol等：保留用于严格恢复/计账，不能擅自放宽错误/吞吐上限或重跑成功题。服务/恢复操作不是新的论文表格实验。

## 7. 已发现必须修的具体旧绑定

- budget_control_runtime.py第19行OWNER仍`experiment/organized/dcfrag-new-sef`，该目录已删除；所有新输出必须`experiment/experiment_results/<独立实验>`。
- 25第22行先校验a.endpoint但默认None，未指定endpoint可能失败；两种candidate family与model family必须分开。
- 27仍require eligible_for_smoke/.2并启动BERT服务，绑定旧Random选择；不能拿来直接跑新模型。
- 32/33固定.2、.05/.1/.3/.5和旧v3/旧prefix；34默认relative F1 2%且未约束EM，不能作为用户『EM/F1下降最小』的已批准选择规则。
- 31将tau格式化为.2f：.003/.006可能合到.00/.01，必须改精确命名。并且source fingerprint包含limit而prefix复制只改identity，需要严核验不覆盖旧结果。
- run_end_to_end_full硬编码旧owner；服务启动在03/04/27仍旧BERT入口/不指定2048；random服务批大小4尚未冻结到总控。
- README仍写5064更新与organized，实际等权训练2532更新；Copy manifest是原复制来源，不是当前执行配置。
- 候选快照、QA基线目录存在历史路径变化。不能按旧绝对路径猜成功，执行前枚举真实文件、closed、ID、prompt/hash，失败就停止。

这些仅语法compile通过不能发现，因此『已复制脚本』不等于『已安全可跑全部新实验』。

## 8. 最小执行顺序

1. 先确认范围：不重跑任何纯DCD实验；允许固定DCD池+新SEF及其数量控制，这是完成论文主表必须项。
2. 在独立dev数据上确定最终Dense/Random tau，明确EM/F1最大允许回退（百分点/相对值）或仅报Pareto。不能在最终3000题调到最好，再当独立测试。
3. 冻结两模型/checkpoint/tokenizer/2048处理与tau，输出新的最终实验配置；本轮阈值起点.009/.569不提前说QA最优。
4. 三个数据集串行，12核心条件先新score→过滤→QA，按1/10/100门禁/full批准复用成功prefix。
5. 用新Dense保留数量派生9动态控制条件；候选不重新检索，合法相同输入可复用。
6. 离线评分/统计/误删/hop/长度/压缩，写耐久metrics register，唯一question-level结果自动导表。
7. 同步8表中需要更新的6表、方法及中英文摘要/结论，DCD覆盖/参数两表保持；论文按最终方法写，不出现版本相关叙事。

## 9. 若绝对禁止任何名字含DCD的执行

则只能更新Native20+Dense/Random的SEF-only结果，不能更新完整DCF-RAG行及与它相关的资源/动态控制/stats。必须从论文删除完整系统的新模型声称，或保留BERT作为完整系统模型；不能一半表新ModernBERT、一半表旧BERT却称同一系统。建议采用前述『DCD算法不重跑，仅固定其池测试新SEF』范围。
