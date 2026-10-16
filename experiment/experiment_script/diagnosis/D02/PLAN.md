# D02：问题条件化桥接关系迭代排序

rollback_baseline: 0d6e2fd0de111b6b2d422d06301c28354b0a81ee
quality_champion: 不变，D01/DCF参考；本候选初始hold。

假设：对固定DCF最终集合，用有原文证据的关系三元组更新桥接实体frontier、迭代重排，可改善答案质量，而无需提高FCR。

## 固定机制（运行前登记）
1. 一次非thinking结构化抽取：问题+最终原文段落，最多共8条、每段2条subject/relation/object/quote，实体必须逐字在quote中，quote必须逐字在对应段落中；关系标签允许简短转述，无法由逐字匹配保证语义蕴含；不生成答案/思维链。无效事实丢弃并登记，不当作已验证关系。三元组全体提前抽取，但下一步评分仅使用已选段落中的事实。
2. 用bge-reranker-v2-m3对原问题评分，第一段取静态相关性第一。
3. 每次从已选段落合法事实中建立多个桥接实体（object优先，其次subject），连接剩余段落标题或正文完整实体词组；不排除已选标题实体，因为其他段落仍可能解释该实体；最多保留3个候选实体，原文quote只取涉及frontier的已选事实，最多4条。
4. 用`原问题+frontier实体+已选事实引文`重排全部剩余段落。将静态与条件排名按等权normalized reciprocal rank融合（两路各0.5），不是混合未校准logit；每步仅选1段，重新更新frontier。没有可连接frontier时按静态排序继续，并明确记录no-frontier，不伪称激活。
5. 保留全部原段落，不改写QA文本/提示、不删除/添加证据、不插入抽取事实给QA。完整排列交给原QA模型。

保留3个候选实体是frontier alternatives，不是beam search完整路径；不声称全局最优链。此版本不训练分类器、不更换模型、不用gold抽取/排序/判断。

## 验证
三集canonical前1→10→100；每数据集进程串行workers5；D01仍运行时等待其退出，避免共享服务过载。gold只在本阶段全部生成完成后读取评分。
参考：冻结DCF成功item精确payload、生成、runtime/index/文本hash核验后复用，另报告已有D01统一重排同prefix作为描述性参照，避免把静态reranking收益误归条件化机制。历史参考与当前服务可能有波动，不称严格因果。
指标EM/F1、ER/FCR、Recall1/2/5/coverage5/full5、完整链条件EM、K/tokens/calls/耗时、frontier激活率、合法/非法facts、changed-order和逐题regression。
10题F1低于DCF超过2pp或EM低于超过5pp时hold并逐题诊断，不扩100；其余自动100。候选改善仍hold，待100审计与full明确授权。此前D01全量授权不覆盖D02。

每query至多1次关系抽取(max_tokens=2500)+1次最终QA(max2000，最多一次原受限格式恢复)，最多K<=20次rerank。三集100合计上限300抽取+300QA+300恢复，rerank<=6000；所有服务127.0.0.1，禁止重定向，无网络自动重试。成功per-item/checkpoint只复用，失败不自动掩盖。

## 阶段
- [complete] 实现与5项无模型单测/语法检查
- [complete] 初版369eb8c冻结及首题试跑；wiring_no_activation，不能视为机制通过
- [in_progress] r1修复过严关系标签逐字校验/只标题连接限制，原结果保留D02，新输出D02-r1；基线369eb8c；同首题重启

首题输出有7条事实被拒，主要为consists of与原文consisting of等关系标签转述；原静态首段中的实体可在其他正文出现却不在标题，导致条件化零激活。r1只修抽取/连接协议，不调融合权重或利用gold。关系引文逐字并不证明三元组语义正确，后续审计需检查。
- [complete] 同prefix smoke1/10，失败归因；MuSiQue通过并完成100，Hotpot/2Wiki退化hold
- [complete] 汇总报告与hold结论（未更新论文）

r1 freeze d97e41f。MuSiQue100：DCF F1 38.28、静态40.82、迭代41.27；EM27/29/29；FCR41不变。条件化相对静态仅+0.446pp F1且EM不变、仅2题F1变化，不认为已证明有效。54题激活/34题不同于静态顺序；合法事实179/拒绝254。Hotpot10迭代F1 -9.67pp、2Wiki -10pp不扩100。r1合计120抽取+40新QA+509rerank，0恢复/失败；报告D02-r1/REPORT.md。旧full授权不覆盖本候选，保持hold。

## 本次MuSiQue full续跑
用户对“D02当前版本继续MuSiQue1000题”回复“允许”；仅musique，Hotpot/2Wiki不扩大。授权D02-r1/FULL_AUTHORIZATION.json。回滚基线8163b28。新增full编排不改抽取、frontier、rank融合、QA或评分；语义contract逐字段相等，原scripts hash核验后保留原success指纹，执行源码/commit另记full-execution。100题成功前缀直接复用；新增最多900抽取+900QA+900限定恢复+18000rerank，均loopback/workers5。未完成前不声明全量结果，不晋升或改论文。
- [complete] 授权范围核验、source freeze c843e68和full启动
- [complete] MuSiQue1000完整计数、指标、资源及相对静态配对审计

全量：迭代EM32.1/F1 43.2043 vs原32.9/43.9064、静态31.9/42.8085；相对静态F1+0.396pp CI包含0。521激活，479未激活仍走静态导致主要损失；247无合法facts；完整链497题组贡献总体F1 -0.694pp。保持hold，不晋升。输出D02-r1/full-diagnosis/REPORT.md、INTERPRETATION.md及diagnostics/changed-cases.json。追加诊断零模型调用。
