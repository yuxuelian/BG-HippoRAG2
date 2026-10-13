# HotpotQA四配置在线成本100题审计

## 范围、基线与授权

用户明确接受已证实的生成输出波动后要求继续成本测量。已纠正“波动不影响F1”的前提，不以这些质量变化阻断成本诊断；不调prompt/模型/SEF、不按Gold挑答案，不推广质量冠军。全量未授权、未启动。

起点30b873b，前缀复用队列冻结17c71bf；首次100题NativeTop5因事实JSON格式parse_error停在82成功，保留smoke100-cost-01。最小括号修复冻结a63cff9，重新从canonical首题完成1→10→100，正式本轮结果在results/bracket-repair-01。修复路径在最终400题中激活0次，全部正常原schema解析。

数据：HotpotQA同一canonical前100题；四臂NativeTop5/Top20、DCD-All、DCD+SEF；每进程一个共享只读索引、workers5，无query整体锁。模型Qwen3.5-9B-AWQ-4bit/temperature0/max_tokens2000/thinkingfalse，BGE-M3与bge-reranker-v2-m3，SEF训练2520步/tau.2/本次cuda:1；全部localhost服务、GPU共享负载，无外部付费调用。索引/语料未改，Gold仅运行后评分。

## 质量与证据指标（每项分母100）

| 配置 | EM | F1 | Recall1 | Recall2 | Recall5 / coverage5 | full-support5 | 最终E-R | FCR |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| NativeTop5 | .61 | .741134 | .415 | .710 | .875 | .76 | .875 | .76 |
| NativeTop20 | .64 | .779467 | .405 | .710 | .870 | .75 | .950 | .91 |
| DCD-All | .64 | .787134 | .410 | .720 | .875 | .76 | .960 | .93 |
| DCD+SEF | .63 | .766372 | .430 | .735 | .900 | .81 | .940 | .89 |

selected-fact Gold coverage=N/A（没有Gold fact标注）。各臂独立在线检索与生成，不作严格同候选/同后端的因果效果比较。

## 阶段耗时（平均ms/query，100条记录）

| 配置 | 检索 | Dense重排 | SEF | QA | 端到端 |
|---|---:|---:|---:|---:|---:|
| NativeTop5 | 3543.3 | N/A | N/A | 834.7 | 4378.2 |
| NativeTop20 | 4330.1 | N/A | N/A | 2114.5 | 6444.7 |
| DCD-All | 3949.2 | 242.2 | N/A | 1758.4 | 5949.9 |
| DCD+SEF | 3318.0 | 202.4 | 1956.0 | 815.1 | 6291.5 |

检索包括逐题embedding/事实筛选/PPR及DCD稠密打分；SEF/QA含HTTP队列和请求处理。索引初始化与单独热身不计请求延迟，不能把查询均值当整个实验墙钟或独占GPU性能。SEF的1406次测量响应全部cold_start=false，热身3次单独保存；无静默冷启动混入。

观察：DCD+SEF相对DCD-All的QA耗时下降，但SEF新增约1.96秒/题，使整体均值由5.95秒增至6.29秒；相对NativeTop20为6.44秒→6.29秒，差距小且服务负载/独立检索有混杂，不作显著加速声明。更适合保留“生成输入压缩”定位。

## 调用与资源

| 配置 | LLM调用（事实+QA） | Dense请求 | SEF请求 | prompt / completion / total tokens | 平均context |
|---|---:|---:|---:|---|---:|
| NativeTop5 | 200 | 0 | 0 | 382293 / 6230 / 388523 | 5.00 |
| NativeTop20 | 200 | 0 | 0 | 639961 / 6234 / 646195 | 20.00 |
| DCD-All | 200 | 100 | 0 | 531357 / 6302 / 537659 | 14.04 |
| DCD+SEF | 200 | 100 | 1406 | 395283 / 6384 / 401667 | 6.46 |

LLM token是事实+QA合计，不应直接与论文QA-only prompt列相混。最终400成功题共800测量LLM调用、200重排、1406SEF请求；另12次QA热身、3次SEF热身单独记录。此前失败诊断候选调用不在此表，也不宣称该表等于整个会话消耗。embedding适配器调用时间包含在检索，但没有独立HTTP逐请求账本；不报告无法核验的embedding调用次数。峰值GPU/RSS未专门采样，N/A。

## 协议审计

- 四组各requested100/completed100/failed0/duplicates0，items恰100，ID顺序与固定canonical前100匹配，contract fingerprint一致。
- 请求账本start=response：200/200、200/200、300/300、1706/1706；无error或未知响应。
- 实际并发峰值5、索引实例1；原始数据/索引hash未变。
- 事实有效空集→Dense回退各7/6/6/6题，显式报告；SEF空集回退0。
- 400题阶段之和≤端到端且差值<50ms，均值逐item独立复算与summary一致。
- 四臂首题/10题只测一次，后续自动复用成功prefix，未为100题重复测成功ID；格式修复前的82题不混入。
- 项目docs/rag-experiment-metrics-register.md逐summary登记；审计JSON为results/bracket-repair-01/audit-100.json。
- 本次所属SEF服务已显式shutdown；其他服务未停止或修改。

## 与既有同题质量参考

Native5 F1.751377→.741134；Native20 .789467→.779467；DCD-All .796467→.787134；DCD+SEF .766467→.766372。为独立实时检索/双后端生成，不解释为算法退化或无损证明；不能说波动不影响F1。当前仅成本诊断，selection=hold/no quality promotion。

## 下一步与决策

协议审计通过，recommend full cost measurement（限资源测量，非质量推广）；应先由用户批准。可以基于本轮100成功前缀，完成Hotpot四臂各1000题剩余900题；另外2Wiki/MuSiQue需按同固定协议串行先完成各1/10/100审计再全量。不静默把Hotpot100题耗时当三数据集1000题论文值，不修改论文。

全量若继续，须保留同冻结测量源码和固定prefix；新增仅调度/汇总身份变化不可导致重跑既有成功题，指纹需显式校验。源代码/文档提交不含结果、日志、缓存或模型。
