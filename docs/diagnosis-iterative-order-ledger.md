# D02 问题条件化迭代排序候选台账

## 候选与协议

- rollback: 0d6e2fd；原始D02 freeze:369eb8c；首题修复r1 freeze:d97e41f，repair rollback369eb8c。
- output: `experiment/experiment_results/diagnosis/D02-r1`；初版失败保留`diagnosis/D02`。脚本源`experiment/experiment_script/diagnosis/D02`。
- hypothesis: 固定DCF最终集合，已选证据的原文桥接实体与关系引文更新条件query，迭代rerank剩余段落，等权reciprocal-rank融合静态与条件排名。最多3个frontier实体是备选，不是完整beam搜索；不生成新QA证据，不训练、不用gold。
- 固定模型QA/抽取Qwen3.5-9B-AWQ-4bit，127.0.0.1:9999；reranker bge-reranker-v2-m3，127.0.0.1:12002/v1；thinkingfalse双旗标。抽取max2500，最终QA沿用原max2000/提示/解析；最多1次限定格式恢复，无网络自动重试。
- 数据集canonical first1/10/100，单集文本读取hash_id/content，不加载向量/图/本地模型，workers5，数据集串行。抽取最多8条/每段2条；实体/quote逐字grounding，relation label允许转述，不保证语义蕴含。
- H0: 冻结DCF成功item，逐条payload/文本hash/runtime/index/contract核验；QA完全相同输入才能复用D01成功结果。H0不重跑；D01静态rerank同prefix另报告。
- 预算：三集100最多300抽取+300QA+300受限恢复，最多6000rerank，均loopback。初版首题另1抽取+1rerank，最终QA复用。
- 质量门禁：10题F1下降>2pp或EM下降>5pp，hold且不扩100；无gold调参/换题。full需新授权，D01全量授权不覆盖。

## 接线修复

初版首题多数事实被关系标签逐字匹配拒绝（consists of vs consisting of），只匹配标题且排除已选标题实体造成零激活；不能视为有效条件化验证。r1只修schema-grounding与可连接正文实体规则，保留实体与quote逐字校验，从同一首题重启。7项无模型单测通过。未根据gold改变融合或选择策略。

## smoke10

| 数据集 | DCF EM/F1 | 静态rerank F1 | 迭代EM/F1 | ΔF1 pp | FCR | 条件化激活 | 决策 |
|---|---|---|---|---|---|---|---|
| Hotpot | 60/78.67 | 69.00 | 60/69.00 | -9.67 | 90%，不变 | 6/10 | hold，不扩100 |
| 2Wiki | 80/80.00 | 70.00 | 70/70.00 | -10.00 | 90%，不变 | 3/10 | hold，不扩100 |
| MuSiQue | 50/54.00 | 54.00 | 50/54.00 | 0.00 | 50%，不变 | 6/10 | passed，自动100 |

退化已逐题审计：Hotpot Bi-fuel→Hydrogen vehicle，完整证据仍在且该题迭代排列与静态相同；Harrison County→Harrison属答案表达敏感性。2Wiki比较两电影国家Yes→No，完整集合不变；抽取遗漏目标电影国家而保留American等宽泛属性，桥接可能被常见词引导。不是已证明的索引/ID错误，不按测试gold补规则。

选择始终hold，不晋升；条件化激活不等于真正提高答案或充分利用关系。新增抽取调用和rerank需计入成本。

## MuSiQue smoke100审计

100/100完成，失败/重复0。DCF EM27/F1=38.2813，静态重排EM29/F1=40.8234，D02-r1 EM29/F1=41.2693；相对DCF +2pp EM/+2.988pp F1，相对静态仅+0.446pp F1、EM不变。ER=72.0833%、FCR=41%、K=12.24、最终QA平均prompt2149.51，集合/段落/原文不变。Recall1/2/5/coverage/full5见绝对summary。前缀不同阶段不重复调用。
54/100题激活frontier，34/100题最终排序不同于静态；合法事实179、拒绝254。相对静态仅2题F1变化，均未改变EM：一题0→0.5，一题0.054→0；不能据+0.446pp认定条件化机制有效。首题与10题前缀不可改换，未按测试调整参数。
全部r1新调用：120抽取+40最终QA、509 rerank，0恢复、0HTTP失败；另初版失败首题1抽取+1rerank。r1实际token457957（prompt401758/completion56199），包含抽取；80个QA结果精确payload复用，不计新调用。成本为ordering+QA replay，不是端到端。
selection: hold；不晋升、不改论文、不执行full。建议先在训练/dev改进关系覆盖/实体类型约束并设计静态消融，若仍要验证此固定版本全量，必须用户明确授权（可仅MuSiQue或知情包含10题退化集）。报告`experiment/experiment_results/diagnosis/D02-r1/REPORT.md`，退化上下文及trace在regression-audit.json；源freeze d97e41f，5→7项单测通过。

## 用户要求继续后的离线追加核验

baseline: ba9ad4c；只增加离线脚本verify_paired.py，无新模型调用、无参数/预测修改。输出D02-r1/paired-verification/REPORT.md及verification.json，原summary不覆盖。
MuSiQue100相对DCF：F1 +2.988pp，paired bootstrap95% CI [-2.060,8.277]，Wilcoxon raw p=.2337；EM+2pp，CI[-3,7]。相对历史静态：F1 +0.446pp，CI[-0.162,1.500]，raw p=.6547；EM差0。每指标跨3集×2比较6次的事后探索Holm校正均未显著，不声称等效或机制有效。
54个active题相对静态均值F1 +0.826pp；46个inactive题差0。41个完整链题相对静态EM/F1均无变化；2个F1变化全部来自不完整链题。因此现有证据不支持“迭代修复完整证据利用”这一具体机制主张。
新发现：原D02首轮静态rank与历史D01静态rank，2Wiki10/ MuSiQue100各1题不同；请求payload完全相同，微小得分波动使近分项换序。必须区分“相对本次首轮静态不同34题”和“相对历史D01顺序不同35题”。前者是算法内顺序改变，后者含后端波动，不能全部归条件化机制。已选prefix引文、集合/ID/指纹核验通过。
初次离线核验强制静态rank相等而触发断言；后改为记录不一致并收紧比较解释，未修改任何在线结果或重跑模型。决策仍hold；下一在线扩样需用户明确批准D02范围，不继承D01授权。

## MuSiQue full新授权

用户对“D02当前版本继续MuSiQue1000题，复用已完成100题”回复“允许”。范围仅MuSiQue，不含Hotpot/2Wiki；授权D02-r1/FULL_AUTHORIZATION.json。回滚8163b28，full编排freeze c843e68；方法仍d97e41f，不改参数。
preflight通过服务模型、原scripts hash、所有语义contract、100成功prefix指纹核验；原contract/items不覆盖，执行身份另记musique/full-execution.json。full进程已启动，workers5；最多新900抽取+900QA+900受限恢复+18000rerank（实际复用可减少），全部loopback，无新SEF/索引/权重加载。源脚本diagnosis/D02，执行副本D02-r1/full-scripts；日志D02-r1/logs/musique-full.log，结果musique/summary-1000.json。selection仍hold，待完整审计，不提前称有效或修改论文。

## MuSiQue full完成后诊断

1000/1000，失败/重复0，原序EM32.9/F1 43.9064，静态31.9/42.8085，迭代32.1/43.2043；同集合ER75.6/FCR49.7不变。相对原序F1-0.702pp CI[-2.601,1.235]；相对静态+0.396pp CI[-0.206,1.022]，Wilcoxon raw p=.1767/Holm两比较p=.3535；不显著、不称等效。48错→对/56对→错（vs原），7/5（vs静态）。decision passed只是未触发原阈值，selection仍hold、不晋升。
前100 +2.988pp、后900 -1.112pp。521激活题相对原F1+2.102pp，479未激活题-3.752pp；247题没有合法事实，子组-5.347pp。程序无frontier仍走静态顺序是可确认行为：无依据也重排，静态损失抵消有效子组收益。325最终顺序异于内部静态，675仍相同；历史静态与内部首轮13题排序不同。
合法1748/拒绝2733：实体grounding2148、quote487、per-passage cap96、长度2。问题参数未参与frontier优先级、多实体不是路径beam、宽泛属性可占frontier、固定静态起点不回溯；这些是设计限制，不用test gold修规则。
Recall1/2/5提高，但Full@5 30.5→27.4；gold全链末位5.20→5.94/span3.63→4.65。full5丢失/新增子组均微增F1，不能把总体退化因果归于full5下降。完整链497题组贡献总体-0.694pp F1，是主要损失位置。
实际1000抽取+333QA+4574rerank、0恢复/失败，667成功QA精确复用；3,912,979 LLM token，抽取3,182,821约81.3%。不把实验复用当线上低成本。
报告`D02-r1/full-diagnosis/REPORT.md`及`INTERPRETATION.md`，逐题上下文/trace `changed-cases.json`，统计/机制`diagnostics.json`。源分析diagnose_full.py；本轮baseline c843e68，仅离线零调用，无运行参数修改。事后按无激活fallback拼接预测33.8/45.00只能生成待验假设，绝非新实测结果/主表。
下一建议：开发集定义路径验证与abstain，无桥接保留原序，仅局部组织明确依赖的段落；不得直接测试集调权重。
