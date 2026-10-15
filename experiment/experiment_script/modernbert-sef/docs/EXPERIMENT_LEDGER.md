# SEF模型替换实验台账（唯一推进依据）

## 1. 范围、固定条件与授权

新增用户授权：Dense/Random增大描述性敏感性阈值，直到各数据集相对tau0 F1下降2%；见`THRESHOLD_BOUNDARY_PLAN.md`。不改变正式tau。执行顺序：原24000条件全部完成 → `05_queue_threshold_boundary.py`逐组full探高阈值边界（最多新增60000条件，通常提前停止）→ `04_queue_sef_followup_full.py`后续15000条件。边界结果owner `experiment/experiment_results/sef-threshold-boundary-01`；所有S扩展均等待原24k、无新SEF score/索引/检索。若tau1仍未下降2%，如实记录域耗尽。边界失败则阻断15k，不能把计划记为已完成。

对应论文：`/home/kaibo/DCF-RAG/manuscript-zh.tex`，当前8表；脚本：`experiment/experiment_script/modernbert-sef/`。本台账在论文外保存实验沿革，论文仍按最终方法表述，不写版本过程。

**后续按本台账执行，不按目录里的脚本全跑。**每次推进先刷新实时状态；本台账首次状态来自full-status和成功item实查，不把计划、smoke或部分输出当full完成。

用户明确授权：『后续均无需进行smoke-1/10/100 所有脚本都直接进行full』。绑定本次等权ModernBERT Dense/Random替换、下表范围、三个原固定1000-query数据集，记录为`human_authorized_gate_skip`。不再要求规模门禁或逐组full批准；不包含纯DCD/时延/外部基线重跑，也不包含调阈值/改变模型。cheap preflight、Gold隔离、输出身份/恢复、异常停止、完成后审计不能跳过。模型输出波动与已观察质量回退按描述实验保存，不挑答案、不调prompt。

| 固定项 | Dense | Random |
|---|---|---|
| 编码器 | ModernBERT-base | ModernBERT-base |
| 损失正负权重 | 1:1 | 1:1 |
| 训练 | v4 Dense，seed42，6epoch，batch16×8 | v4 Random，seed42，6epoch，batch16×8 |
| checkpoint | `modernbert_base_weight1/dense/modernbert-base-v4-recall-seed42-weight1-b16a8/checkpoint-step-00001742` | `modernbert_base_weight1/random/modernbert-base-v4-random-negatives-recall-seed42-weight1-b16a8/checkpoint-step-00001742` |
| 正式tau | **0.009** | **0.2** |
| 分类器协议 | 完整XML输入，max2048，batch4，原顺序保留/全空取最大分数1条 | 同左 |
| 当前分类验证最佳tau（仅来源记录） | .009 | .569；正式.2是用户冻结，不从旧selection覆盖 |

checkpoint相对根均为`SEF/outputs/`。推理需独立HTTP服务，不在query worker重复加载模型。QA保持Qwen3.5-9B-AWQ-4bit/temperature0/max2000/两种thinking开关false；所有网络模型调用本机。测试敏感性**只描述，不选参**，正式tau不随曲线改变。

三个数据集记为H=hotpotqa、W=two_wiki、M=musique；每正式条件n1000。runtime/shared index/corpus是`experiment/shared/00_1000_query/`、`01_corpora/`、`02_indexs/`对应封存材料。候选可只读复用，新SEF score/最终input必须重新生成。DCD合并池不是重新跑DCD算法，不能因为arm带DCD而跳过完整系统。

## 2. 状态定义

- **已完成**：存在完整输出/manifest，题数与身份核查通过；分类训练完成不代表RAG完成。
- **进行中**：进程/队列实时运行且成功文件部分产生；未有full summary则不标完成。
- **未开始**：无该新模型/正式tau的full结果。
- **待适配/定位**：旧脚本硬编码或参照路径问题未解决，不可直接运行。
- **保留不重跑**：模型替换不改变该条件；需先找到真实冻结输出并验证可比性。

脚本状态与实验状态分开：复制/compile通过≠可执行完整队列。所有结果在`experiment/experiment_results/<独立实验>/`；归档仅人工确认，shared只读。

## 3. 已完成的准备/诊断

| ID | 任务/arm | 状态 | 执行/核验脚本 | 输出及指标 | 论文关联 |
|---|---|---|---|---|---|
| P01 | v4 Dense/Random数据 | 已完成 | `SEF/ft_script/dataset/06—09` | 各54000train/6000dev，2048、完整gold/query隔离/audit | 方法数据构造、表1训练分母 |
| P02 | 两组等权ModernBERT训练 | 已完成 | `SEF/ft_script/modernbert_base/01_train.py` | 各6epoch/2532update/19checkpoint；metrics/概率/完成标记 | 表1部署/末态行、方法训练设置 |
| P03 | checkpoint召回约束复核 | 已完成 | `SEF/ft_script/modernbert_base/03_select_deployment.py` | 各step1742，部署选择及19概率复核，训练输出deployment-selection.json | 表1，正式checkpoint身份 |
| P04 | 分类验证tau曲线 | 已完成 | `39_validation_threshold_curve.py` | `dcfrag-new-sef/results/weight1-validation-threshold-curve-v1.json`；Recall/Delete/分组 | 参数说明，仅诊断，不替代test EM/F1 |
| P05 | 构造验证pair池QA100 | 已完成，非正式检索full | `40_dev_threshold_smoke.py` | `sef-threshold-development-repair01/summary-100.json`，EM/F1/delete/证据/调用 | 参数冻结来源，不能搬成表7正式测试 |
| P06 | Random模型×Dense负例3000 | 已完成 | `random-on-dense-negatives/scripts/evaluate.py` | Random tau.569删除767/3000=25.57%，非gold弱负例 | 可选验证诊断，不是正式Random tau.2候选结果 |
| P07 | 独立开发Native索引 | 已停止，不再继续 | `41/42` | 语料准备完成、OpenIE格式故障不完整索引保留 | 用户取消选参路线，不进入论文 |
| P08 | 新SEF test1/10 | 已完成历史门禁，不再重复 | `01_test_threshold_sensitivity.py` | H两模型10题；formal不改，回归记录TEST_SMOKE10_AUDIT.md | full前历史诊断，不算论文1000 |

P04—P08不是主结果缺项，不作为新增重跑理由。

## 4. 阈值敏感性full：当前队列（S组）

本次grid：Dense `0,.003,.009,.03`；Random `0,.2,.569,.85`。每格为4个tau各1000题，共24个条件；Native20固定候选，新score每模型每候选只做一次。执行`02_queue_test_sensitivity_full.py`总控→`01_test_threshold_sensitivity.py`；**已适配执行**。服务`09_modernbert_inference_service.py`。

| ID | dataset/arm | 状态（首次登记） | 对应论文 | 具体输出指标 | 输出目录 |
|---|---|---|---|---|---|
| S01 | H/Native20/Dense/tau网格 | **已完成full，审计通过**：score1000/1000、QA4000条件，1条length响应一次格式恢复；summary-1000.json已生成 | 表7 Native Hotpot各tau行；表5 Native+Dense正式.009行可复用 | EM/F1、ER/FCR、Recall1/2/5、coverage5/full5、AvgK、delete%、QA prompt/completion/total token、回退、调用/复用/计数 | `sef-test-sensitivity-01/hotpotqa/dense/` |
| S02 | H/Native20/Random/tau网格 | **已完成full，待统一审计**：score1000、QA4000条件，summary-1000.json存在 | 表7若加Random面板；表5 Native+Random正式.2行可复用 | 同上 | `sef-test-sensitivity-01/hotpotqa/random/` |
| S03 | W/Native20/Dense/tau网格 | **已完成full，待统一审计**：score1000、QA4000条件，summary-1000.json存在；1次格式恢复 | 表7 Native 2Wiki各tau；表5正式Dense行 | 同上 | `sef-test-sensitivity-01/two_wiki/dense/` |
| S04 | W/Native20/Random/tau网格 | **进行中**：score1000，QA510/4000条件（实时快照），summary尚无 | 表7可选Random；表5正式Random行 | 同上 | `sef-test-sensitivity-01/two_wiki/random/` |
| S05 | M/Native20/Dense/tau网格 | 已排队，未开始 | 表7 Native MuSiQue各tau；表5正式Dense行 | 同上 | `sef-test-sensitivity-01/musique/dense/` |
| S06 | M/Native20/Random/tau网格 | 已排队，未开始 | 表7可选Random；表5正式Random行 | 同上 | `sef-test-sensitivity-01/musique/random/` |

根为`experiment/experiment_results/`。实时状态`sef-test-sensitivity-01/full-status.json`，每组summary-1000.json、scores/、tau-*/items/与requests/是权威。不要再跑对应Native主实验：S组正式tau成功结果核验后复用到M01/M02。原论文表7仅Dense且还有DCD来源行；DCD来源tau曲线在S组未覆盖，下节S07需决策，不能说S01—06已更新整张表。

| ID | 条件 | 状态 | 范围决策 |
|---|---|---|---|
| S07 | 固定DCD池+Dense的tau敏感性，3集 | 未开始，暂不调度 | 若原表7的DCD行保留，须追加**只重过滤/QA**，不重跑DCD检索；若严格不做任何DCD来源曲线，则删除该表相应行，仅报告Native曲线。不能用旧BERT DCD tau行配新ModernBERT Native行。该可选追加不包含于当前24条件预算，先作者明确保留/删除。 |

## 5. 正式SEF主实验（M组）：4种策略×3集

每行H/W/M各1000题；各数据集状态独立。基础metrics统一`EM/F1/E-R/FCR + AvgK + QA prompt tokens + n`，分类连续分数/保留keys/回退及request计账同时保存。

| ID | arm标识 | H/W/M状态 | 执行脚本（目前状态） | 论文准确位置 | 输入/输出/依赖 |
|---|---|---|---|---|---|
| M01 | `native-dense-sef` | H已完成/W已完成待审计/M排队 | 43/44，**可运行** | 表5 Native `Top-20+Dense-SEF`三集指标；表4 Native20→DenseSEF行 | S01/S03/S05正式tau.009，不新增重复QA；输入原Native20，score新Dense |
| M02 | `native-random-sef` | H已完成待审计/W进行中/M排队 | 43/44，**可运行** | 表5 Native `Top-20+Random-SEF`三集 | S02/S04/S06正式tau.2复用；score新Random，不能用自身97.6%随机负例率替代实际检索删除率 |
| M03 | `dcd-dense-sef`（完整DCF-RAG） | 已排队，等待S全完成/H-W-M均未执行 | **03_run_sef_followup_arm.py + 04_queue_sef_followup_full.py已适配**，不使用03旧总控 | 表2 `DCF-RAG`行；表5 DCD `Dense-SEF`行；表4 DCD-All→DenseSEF行；表8比较后者 | 输入**固定**DCD-All候选，不重新DCD检索；Dense.009，输出新score/最终集合/答案/usage |
| M04 | `dcd-random-sef` | 已排队，等待S全完成/H-W-M均未执行 | **45+46已适配**，不使用27旧BERT总控 | 表5 DCD `Random-SEF`行；Dense-vs-Random正文 | 同一固定DCD池，Random.2；与M03同prompt/模型/候选ID/order |

单阈值主实验总12组/12000 QA条件，其中M01/M02共6000条件在S组正式tau已计算/排队，可复用，不再追加；M03/M04仍6000条件。新SEF不能复用旧BERT score或未经完整payload身份验证的答案。

## 6. 动态数量控制（C组）：3种策略×3集

x_N(q)=M01实际保留数量；x_D(q)=M03实际保留数量。数量由新SEF决定，旧x不能沿用。每行均H/W/M各1000题。

| ID | arm | 状态 | 脚本（目前状态） | 表格/指标 | 依赖与必要性 |
|---|---|---|---|---|---|
| C01 | Native `Top-x_N(q)` | 已排队，等待S/M | **45(native-at-xN)+46已适配** | 表5 Native `Top-x_N(q)`EM/F1/E-R/FCR、AvgK/prompt/n | 原Native排序取新M01数量；只QA不检索 |
| C02 | Native `Top-x_D(q)` | 已排队，等待S/M03 | **45(native-at-xD)+46已适配** | 表5 Native `Top-x_D(q)`；公平比较正文/CI | 原Native排序取新M03数量；是SEF预算控制，不是DCD参数实验 |
| C03 | 固定DCD合并顺序 `Top-x_D(q)` | 已排队，等待S/M03 | **45(dcd-prefix-at-xD)+46已适配** | 表5 DCD `合并顺序Top-x_D(q)`同6指标 | 固定DCD池前缀取新数量，与M03比较监督选择；不重新DCD算法 |

最多9组/9000 QA，合法相同payload成功结果核验可减调用。不能删除C02/C03却保留论文『逐题等数量』完整系统结论。所有C只对Dense部署计数，与当前11行表一致，不额外扩大Random动态控制。

## 7. 保留不重跑的参照（B组）

| ID | 条件 | 论文位置 | 状态/限制 |
|---|---|---|---|
| B01 | Native Top5 | 表2 HippoRAG2、表5 NativeTop5、表8配对baseline | 历史结果已用于稿，但旧`experiment/sef-budget-controls/results/full-budget-v1`路径当前缺失。**先定位真实冻结答案/usage**；不得从另轮Native5悄悄代替。未找到则专门询问/登记同协议重放。 |
| B02 | Native Top10 | 表5 NativeTop10 | 同上，定位与prompt/model/parser核验后复用 |
| B03 | Native Top20未过滤 | 表5 NativeTop20、表4前项 | score候选原快照存在；S组tau0可提供当前同协议QA，作为baseline需明确来源并统一表5/paired。无须再次QA。旧表整数token/均值不能盲抄。 |
| B04 | DCD-All未过滤 | 表5 DCD完整合并池、表4前项 | 候选快照存在，原主表对应QA来源仍需定位；如不符新QA契约，应登记一次固定同池QA重放，不重跑DCD检索。 |
| B05 | DCD候选覆盖/来源/raw重排联合 | 表3 tab:dcd全部行及来源分解 | 不重跑；固定候选和既有分析保留 |
| B06 | DCD窗口/配额敏感性 | 表6 tab:sensitivity全部行 | 不重跑；含独立QA结果不受SEF更换影响 |
| B07 | CatRAG/PropRAG | 表2外部行 | 独立效果对照，用户排除重跑，原样保留 |

旧Native/DCD参照是否需要QA再跑由可比性核验决定，不默认花调用也不默认删除。B05/B06不在full队列。

## 8. 离线派生与论文同步（A组）：没有额外推理

| ID | 分析任务 | 状态 | 脚本/来源（须适配者注明） | 论文表/行或正文 | 输出指标 |
|---|---|---|---|---|---|
| A01 | 新训练/验证部署+末态 | 训练已完成，汇总待执行 | saved probabilities +03_select_deployment +新验证report | 表1三行、方法模型/训练/阈值 | Step、Recall/F1/AUROC/Delete/minRecall、TP/FN/TN/FP，末态2532；正式.2的Random指标须重算，不抄.569选模指标 |
| A02 | 新SEF训练数据/长度 | 数据已完成，论文待更新 | v4 READY/audit、tokenizer/训练manifest | 方法、实验配置；512→2048、weight1、batch16×8；query数 | 60000分母、train/dev/query/hop计数、2048完整输入规则 |
| A03 | 主结果与压缩表汇总 | 未开始，等M | 02/22评分，05/23/30汇总；旧固定arm需适配 | 表2DCF-RAG，表4六行，表5所有受影响行 | EM/F1/E-R/FCR、AvgK、QA token、context/token删除率；唯一逐题来源 |
| A04 | Dense-vs-Random对照 | 未开始，等M01—04 | 26_summarize_sef_model_ablation.py；来源/identity核验 | 表5四SEF行、正文选择默认模型 | ΔEM/ΔF1/ΔE-R/ΔFCR、paired CI、K/token差异；不预设Dense胜 |
| A05 | 逐题数量公平统计 | 未开始，等M/C | 36_paired_fair_context_stats.py、23等 | 表5之后正文、结论等数量限定 | ΔEM/F1/FCR、bootstrapCI、Wilcoxon/McNemar/Holm、equal-count核验 |
| A06 | DCF-RAG vs HippoRAG2配对 | 未开始，等M03/B01 | 37_paired_stats_dcd_sef_vs_native_top5.py | 表8 tab:stats三行、中英文摘要/表2差值/结论 | ΔEM/F1/FCR、F1CI、3类Holm p；p<1e-5显示趋于0但原值保留 |
| A07 | gold误删/链破坏/hop | 未开始，等M | 07_analyze_sef_hops.py/analyze_sef_hops；新score/QA匹配 | SEF结果分析；MuSiQue2/3/4hop | hit-gold误删率、removedqueries、chainbroken、pre/post E-R/FCR、分组n/答案 |
| A08 | 2048输入与长短风险 | 未开始，等新score | 需新长度审计入口（旧512审计不直接复用） | 原512长度审计正文/局限必须更新或删 | model-token长度分布、>2048、gold/non-gold长短保留率，不能按BERTtoken计数 |
| A09 | 敏感性full汇总 | 进行中依赖S | 43/44 fullsummary +新offline曲线；32/33/34旧默认.2/2%策略不可直用 | 表7Native各tau行；Random若不扩表只写描述 | 相对正式tau的ΔEM/F1、ER/FCR、K/delete、QA token/节约、fallback；不生成argmax参数 |
| A10 | 计算负担 | 不需额外推理，等M更新K | scores候选对数+source池 | 统计显著性与输入规模正文 | Native分类20，DCD分类池大小；30重排不变；保留K/token要新算 |
| A11 | 论文整体同步 | 未开始，等A全部审核 | 后续自动导表/手稿edit，不能先改结果 | 8表中6受影响、摘要/方法/结果/结论 | 不保留旧显著性结论或旧压缩范围作为新模型预设；论文无版本叙事 |

## 9. 禁止/不再关注实验（X组）

| ID | 脚本 | 处理与理由 |
|---|---|---|
| X01 | 06、10、11、12、38及对应DCD helpers | 纯DCD覆盖/参数/配额/独立敏感性不重跑，保留论文表3/6 |
| X02 | 13排序控制、14回退对照 | 当前论文无独立排序/回退效果主张，排除；既定top_probability_one只统计触发 |
| X03 | 15/16 HTTP和pipeline时延 | 不跑，论文不主张速度；旧结果论文外保留不自动归档 |
| X04 | 41/42独立dev索引 | 已停止，不恢复；用户澄清只敏感性不选参 |
| X05 | 03/24/27/33历史综合总控 | 不直接执行，会携带旧参数/路径、DCD或不需要条件；本轮重建按本台账的SEF专用队列 |
| X06 | 40构造验证池QA | 已完成，不重复；不能冒充真实检索test或formal full |

## 10. 执行队列与预算（后续不再做规模smoke）

1. 当前S01—06持续直接full。检查每组summary/请求闭合/模型身份，不对测试曲线挑参。
2. 将S组formal tau结果用于M01/M02，避免重复6000主条件QA。将Native tau0同payload结果按哈希核验为B03。
3. 定位B01/B02/B04当前有效文件；发现缺失或不可比先登记，不从随机旧目录凑数。
4. 新建/适配M03/M04 fixed-DCD-pool SEF专用full队列，三个数据集顺序；不运行DCD检索参数。
5. M01/M03完后C01—03直接full，成功输入完全相同则复用。
6. A01—11离线重算、completion审计、唯一数据导表；最后才同步论文。

当前敏感性24条件×1000=24000QA条件，已存在80历史smoke条件合法复用，去重实际调用少于条件数。M01/M02在S中，不另加；M03/M04最多6000，C最多9000，合计本轮最多39000个唯一计划QA条件（未扣相同payload去重/已有成功；不含B参照可比性问题和S07可选DCD来源曲线）。不能把线程数当额外调用倍数。

本台账的后续direct-full授权在清单范围内，不包含新的网格、模型、QA预算或额外实验设计。protocol_failure停止/诊断/修复重新freeze，不假装full通过；无需因修复再次做1/10/100，但便宜单元测试/preflight仍执行。所有summary及时登记docs/rag-experiment-metrics-register.md。

## 11. 每次状态更新要求

固定ID不改，更新状态/实际脚本适配状态/真实路径/n/failed/duplicate/完成时间/审计结论。只有summary+success item闭合才完成；不得依据日志『started』标已完成。结果文件不用提交，台账/源脚本允许提交。后续推进必须阅读本表和实时full-status，不再重新猜要跑哪些脚本。
