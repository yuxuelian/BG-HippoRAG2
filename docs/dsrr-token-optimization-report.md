# DSRR A–D降token实验最终报告

## 范围与复用

HotpotQA canonical前100，初始同Native5，强制DSRR，SEF/DCD关闭；每项先固定1题启动，再100题，均100/100成功、0失败/重复、实际峰值10query workers。A–D语义裁判并发3；直接QA及原强制链的答案和语义评分全部只读复用，没有重新调用。A有退化未累积；B/C无满足全面质量保护亦未累积，故A–D都是同原强制链父版本上的单变量实验，不是A+B+C+D联合版本。

原运行freeze d344797；A7e439ca，B7146de8，Ce82ed38，Db4857a7。新输入源、模型、预算与初始候选排名不变；每个候选的生成与裁判均使用独立owner和哈希合同。full未启动。

## 统一指标口径

EM/资源/证据为100题。语义分为共同97题：统一排除各arm冲突并集5ab997ad、5ac5632e、5a7c22bb；不修改Gold，不重新裁判旧baseline。此前98题direct81.30/原强制86.40与本表不同是共同样本变化，不是重跑。Semantic Score不是precision/recall定义的F1；按用户的语义F1需求呈现模型评分均值，EM1直接1，其余裁判。Token-F1不纳入主表。

| 配置 | EM% | 语义分% (97题) | 对direct语义增益pp | 总token | 较原强制节省 | calls | 最终GoldRecall% | 完整证据FCR% |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| direct（复用） |58|81.1031|0|121043|—|100|88.5|78|
| 原强制链（复用） |62|87.2887|+6.1856|655649|0|429|94|89|
| A 紧凑输入 |61|83.8454|+2.7423|581041|11.3793%|403|93.5|88|
| B seed状态压缩 |60|86.7732|+5.6701|577521|11.9161%|436|94|89|
| C 子问题工作集 |63|85.5670|+4.4639|631045|3.7526%|437|93.5|88|
| D 最终整合证据压缩 |61|87.2887|+6.1856|636157|2.9729%|424|95|91|

## 结果判定

A reject：省74608token但语义较原强制-3.4433pp，5道语义退化涉及年份、实体、国家及关系；未发现Gold/字段丢失，不按Gold修prompt。
B hold：省78128token，语义仅-.5155pp且保留对direct+5.67pp，但EM-2pp、2道逐题语义退化，无预先非劣证据，不称完全保质。查询失去全文后更多补检索，calls436 vs429，故不是所有环节都便宜。
C hold：省24604token，EM+1pp但语义-1.7217pp，4道退化，不能以EM掩盖语义；小工作集失败时恢复全池会抵消节省。按词面选证据不是最优多跳选择，可能产生自信错误，不基于测试Gold修选段。
D hold/最佳保质方向：省19492token（2.97%），语义均值与原强制相同，最终Recall+1pp/FCR+2pp，仍比direct高6.19pp；但是EM-1pp、3道语义退化与其他题改善抵消。因此满足平均语义保留，不满足严格逐题/EM不退化，不能宣称已保证所有质量维度。D原强制token倍数5.42降至5.26，节省有限，不夸大为大幅优化。

**最终未晋升任何候选替换质量champion，原强制链仍保留。** 若接受小幅EM波动、优先平均语义，则D可作为待验证候选；若优先token且可接受-.52pp语义，B更有工程潜力。当前任务不能用“全都优化成功”作结。

## 配对稳定性

同97题 paired bootstrap10000 seed42，语义相对direct的95%区间：A[-2.9278,+8.7629]pp；B[+1.0309,+11.3402]pp；C[-.6907,+10.3093]pp；D[+.5155,+12.3711]pp。属于固定前缀诊断、未做多重比较校正，非独立泛化证明。裁判非绝对真值，Gold冲突未解决，不强行发布100题正式语义均值。

## 成本、审计与限制

A/B/C/D新裁判39/40/37/39次，共155次；judge token分别56188/54381/51516/57007，共219092，全部单列不计RAG；baseline的80次评分无重发。RAG token是每题逻辑实际usage汇总，含恢复，若相同payload命中本run请求缓存则逻辑重复计数，不等于新增HTTP净支出；fact-rerank/embedding计费未完整并入，不报完整端到端费用或速度。初始召回为冻结回放、补检索live。首次smoke1成本单列在smoke1文件，不加入100题主表。

所有候选初始100题ID和Native5与direct逐一核验，机器报告audit.json保留退化题、真实请求路径与上下文IDs。C/D的engine事件working_context是transport压缩前视图，不能当作真实模型可见集；真正发送文本以requests.payload为准。本表GoldRecall是最终保存工作库覆盖，不冒充被模型实际读取覆盖。此限制是保守不晋升的原因之一。

源码位置experiment/experiment_script/ablation/ABL02-dsrr-only/optimize_dsrr_tokens.py（当前D），各历史candidate commit及owner/scripts保留冻结版本；公共汇总脚本experiment/experiment_script/evaluation/report_dsrr_optimization.py。
输出：experiment/experiment_results/dsrr-token-opt-{A,B,C,D}-20261018-v1/smoke-100/；语义输出semantic-metrics-v2/dsrr-token-opt-<X>-20261018-v1-smoke-100/；统一审计experiment/experiment_results/dsrr-token-optimization-report/audit.json。

建议下一单一假设：对B进行保留少量相关证据线索的seed输入设计，或对D验证独立样本；须另立候选及门禁，不在本轮继续基于测试Gold调整，用户未授权full。
