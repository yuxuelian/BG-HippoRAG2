# 审稿补充实验候选账本

## C-review-060cba7
- 回滚基线：36fd188；候选冻结：060cba7。质量冠军不变，本轮不选择新算法。
- 假设/范围：同一次链的Verifier前后分支可隔离最终校验；同一次Dense选择可控制候选来源对照。无生产源码/提示变化。
- HotpotQA原1000题顺序固定，smoke-1仅首题`5a73f2035542993a88ae2ea8`。读取只读封存索引、缓存Native20、ID绑定分解及对应初始答案。
- 运行：`experiment/experiment_results/dense-egr/review-supplement-20261022/C-review-060cba7/{dense-rerank5,egr-verifier-pair}/smoke-1`；强制接管诊断：`C-review-060cba7-diagnostic/egr-verifier-pair/smoke-1`。
- 三次单题运行均1/1成功、0失败/重复；Dense30/rerank5/三分支QA、默认Gate、同首题强制chain及Verifier均有真实执行证据；桥接未触发，不声称已实测补检索。
- 逻辑QA调用5次，其中缓存命中1次，实际新增4次API；新增API输入6869、输出360token（Dense两次2984/143，诊断两次3885/217）。Native初始QA复用单列、不计本轮新增。
- 模型Qwen3.5-9B-AWQ-4bit/9999、Embedding bge-m3/12001、Reranker bge-reranker-v2-m3/12002，均loopback；Gold仅离线评分。
- 缺陷：首版未抓取底层Embedding已有usage，且命名“actual_new_usage”含逻辑缓存量，需修正；不据此作完整成本结论。
- 选择：hold。启动与主要指标接线有效，资源用量采集不全，后续5274306复测同一首题，不覆盖首版目录。
- 6项单测通过；首题准确率不判收益，无CI，不回填论文。

## C-review-5274306
- 回滚基线：060cba7；候选冻结：5274306。
- 唯一变化：资源HTTP响应线程局部采集、逻辑/新增API缓存区分；统计实现对齐已有论文numpy RNG/分位数。生产算法、模型、索引、顺序、提示、预算不变。
- 单测8项通过，新增缓存成本与响应局部usage测试。
- 新结果目录：`C-review-5274306`及`C-review-5274306-diagnostic`；只执行相同首题，不扩展100/full。
- 复测完成：两项默认实验及一项同首题强制接管诊断均1/1成功，0失败/重复；独立校验manifest哈希、item contract、首题ID、真实新增调用数、Dense30/5及配对证据相同断言均通过。
- 实际新增QA API共4次，输入6869、输出360token；逻辑QA共5次，缓存命中1次。默认Gate配对0次新调用，复用Native初始QA单列；强制诊断chain/verifier各1次QA。
- Dense资源响应采集：Embedding1次/31 prompt token、Reranker1次/6065 prompt token；均真实返回usage，不再误记N/A。Dense三分支共用一次候选选择。
- 指标文件包含EM/F1、初始/最终E-R/FCR、Recall@1/2/5/10、MRR/nDCG、K、上下文字符数、逻辑/实际API用量、耗时及覆盖信息。首题EM=0/F1=0.4仅诊断，不据此调参或宣称质量。
- 限制：本题未触发桥接检索；10worker配置下单题实际峰值1，不能据此声称验证了10题并发；生产端到端延迟与独立语义绑定准确率仍N/A。启动日志显示HotpotQA沿用既有MUSIQUE QA模板回退，未改冻结模板；正式扩展前须保留该来源披露。
- 最终选择：hold（实验基础设施smoke-1通过，不作算法质量晋级）。按用户范围停止，不启动100/full，质量冠军不变。

## 现有完整HotpotQA离线统计
- 首版独立统计以Python RNG复算得到EM CI[0.8,4.0]pp，和既有numpy实现[0.8,4.1]pp有Monte Carlo实现差别，不是实验预测不同。新评分器已对齐既有numpy default_rng(seed42)、10000次、linear quantile；未改论文原有CI。
- 不将另两库尚在更新的历史输出作严格同起点对比；最强外部基线需先绑定主表对应逐题来源，未虚构配对。
