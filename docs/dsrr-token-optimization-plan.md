# DSRR A–D token优化计划

## 授权与冻结

用户goal ea1212c8-e126-43bb-a64e-30bcd520bfa7：逐项实施A–D、每项smoke100、比较语义得分及直接QA、最终成本报告，直接QA及既有语义评分只读复用。rollback84072e6。其他会话task_plan/progress/findings/.pi修改不触碰。

## 固定比较

HotpotQA canonical前100，Native5固定同v4，Qwen服务与engine/预算不变，SEF/DCD关，强制DSRR。直接QA唯一基线=experiment/experiment_results/native5-forced-dsrr-20261018-v4/smoke-100/C000，baseline语义=semantic-metrics-v2/native5-forced-dsrr-20261018-v4-smoke-100/C000；原强制链作为质量与成本champion。100题EM不改；语义共同排除已知冲突2题的98题诊断分，新增冲突时统一比较集且不覆盖原评分。原强制语义86.397959%，EM62%，token655649；direct语义81.295918%，EM58%，token121043。

## 串行候选

A 紧凑输入：删重复协议、紧凑JSON，保留全部问题/证据/历史/约束；只减少文本冗余。
B 在已通过质量保护的champion上，seed输入压缩为原问题/未解子问题/历史实体绑定/检索反馈/已试seed，避免全段落重复。回答输入不删。
C 子问题按需工作集：完整证据库不删；保留前序引用、新检索与当前问题相关原文，无法回答时回全库有界读取；必须记录实际visible IDs，防止累计覆盖冒充可见覆盖。
D 最终整合使用短历史及其引用的原始支持段落，无法支持时回全库，不能仅子答案替代证据。

每项独立source freeze→固定item1启动→固定100→离线审计及语义裁判→promote/hold/reject。不得静默将四项合并。质量退化先查实现，不根据Gold调路由/阈值；只有实际节省且保住原强制链收益的候选才累积到下一个。保留失败版本。若质量不支持则报告拒绝，不伪称保证。

## 执行和成本

每arm单Hotpot只读index/10query workers，arms串行；每题原子成功文件恢复。各候选新owner，旧baseline完全只读。外部裁判公共evaluation/semantic_evaluate.py，user prompt_template、3并发、逐题原子写及响应恢复；EM1不调用，baseline评分不重复。外部新调用在每批>20前申请明确预算批准（最多每候选100，4项合计400，重试0，失败不自动扩充）；此次goal并未明确批准具体外部400调用，因此先实现/启动本地可独立工作，在首次外部调用前取得审批。

最终表：EM、语义平均/配对差与CI、初始/最终工作Gold Recall、完整链、调用、真实输入/输出/总token、相对direct倍数及相对原强制节省、回退/错误/并发。judge usage单列不纳入RAG；fact/embedding缺失须明说。比较同样98题语义且100题资源。每项追加ledger/register，不提交runtime输出。

## 完成清单

- [x] 计划与冻结baseline
- [x] A实现、smoke1/100、裁判与审计
- [x] B实现、smoke1/100、裁判与审计
- [x] C实现、smoke1/100、裁判与审计
- [x] D实现、smoke1/100、裁判与审计
- [x] 最终优化报告及逐要求复核

## A本地100题完成，待语义审批
freeze7e439ca；smoke1通过，smoke100 FORCED100/100、0failed/duplicates，peak10。总token581041较原655649少74608（11.3793%）；calls403 vs429；EM61 vs62（direct58），FCR88 vs89。10题答案变化，产物answer-change-audit.json。不能凭节省晋升：EM有1pp下降，语义尚未评分（dry-run39新外部请求），需裁判与退化审计后决定是否累积A到B。用户尚未批准400调用预算，0新增外部调用。

## 当前授权更新
有效goal=8489b487-6375-4c87-b437-fd4651177c3c；用户明确允许本目标全部所需语义模型审计，不再逐批申请。A39次裁判已启动；A–D每批上限100、并发3、无自动HTTP重试，失败/修复额外需求仍记录实际计划和使用，不重复baseline或既有语义评分。

## A语义选择与B登记
A裁判39成功；新增第三冲突5a7c22bb，统一97题direct81.1031%、旧强制87.2887%、A83.8454%。较旧强制-3.4433pp，EM-1pp；明确国家/年份/实体退化，非实现字段丢失，拒绝A作累积父版本，selection reject（节省11.38%不足抵偿质量损失）。B父版本回到d344797原强制，只对seed删除context_all，保留依赖答案/未解问题/尝试seed/检索反馈，回答完整证据不变。A结果与评分保留。

## B选择/C冻结
B100/100、裁判40次完成；token577521（省11.915%），EM60，FCR89，98题语义85.8878较原86.398低.5102pp；selection hold不累积（无非劣证明）。C回原父，子问题lexical top5+前序引用段落，原池保留，工作集拒答后完整原上下文重读；seed/final/fallback不裁剪；切分后仍引用原短ID，不重编号。每逻辑调用可能增加一次full恢复，usage都计。启动1/100+最多100语义获批，输出独立C-v1。

## C选择/D冻结
C100/100语义裁判37完成；token631045（省3.7526%），EM63，FCR88。统一97题C85.5670 vs原87.2887（-1.7217pp），selection hold不累积；EM提升不能掩盖语义退化。D回原强制父，只最终原题/有history时保留原引用段落，空引用保持原文全池，拒答full重读，未删除原库；子问/seed不变。独立D-v1 smoke1/100+最多100裁判已授权。

最终报告docs/dsrr-token-optimization-report.md：全部四项执行审计完成；无候选满足严格全质量保护，原champion保留，D平均语义保持省2.97%，B节省11.92%但语义/EM回落，不伪称已晋升。
