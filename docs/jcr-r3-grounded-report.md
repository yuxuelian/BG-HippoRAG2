# JCR-R3 原文引证与未见Top3：实现及对比报告

## 要求落地

独立src/hipporag/joint_chain_repair_grounded.py，旧JCR/DSRR不覆盖。
1. 每Step含答案、evidence_ids和evidence_quotes，quote规范空白后须为对应原文子串，不要求输出全文；FinalAnswer仍末行。
2. need_retrieval断点必须含known_fact/missing_fact，长seed至少8词、最多1500字符，传入全部previous_seeds和检索反馈，重复时一次完整重判。
3. Native每次取固定候选池Top30，排除当前已有chunk后保留排名最高3条；少于3则报pool exhausted而非伪增。初始5、每次+3，不裁剪，最多23篇。候选池30并非全库穷尽，不能保证所有未来语料均能+3。
4. reintegrate独立状态：同原文证据有界重判一次，不发检索；再次要求reintegration则停止。普通判断、重复seed重判、原证据整合均走evaluate统一严格校验与一次格式恢复，截断也记录usage后进入该入口。
5. 保存逐题/请求/trace；Gold不用于运行；允许语义裁判；direct及既有judge只读复用。

## 版本及缺陷记录

rollback28f2e78，初实现3a2e7ac。v1双层schema字段不一致导致100协议错误，是实现缺陷，结果不得称方法质量。9ba4b69修复并新增测试；v2引文逐字匹配大量拒绝，a8b52b8仅规范空白后重试；v3遇截断绕过恢复，d30fddf接入统一恢复并记录费用，新v4重新固定1/100。不混合不同版本成功输出。历史费用和原始结果保留，未删除。

## v4固定100题结果

| 指标 | direct复用 | R3-v4 |
|---|---:|---:|
|EM% (100题)|58|35|
|语义分% (共同97题)|81.1031|52.5773|
|总token|121043|398633|
|模型calls|100|173|
|完整Gold覆盖FCR%|78|88|

共同97剔除Gold冲突并集，不改Gold/正式EM，不将null评分冒充100题正式语义均值。JCR R2的96题旧语义不能直接与本97题横比。100输出文件完整，但58answered/41protocol_error/1duplicate_seed，**completed100不等于协议通过**。未知答案按真实Unknown保留分母。未跑full。

14次补检索逐条验证：每次3个唯一未见chunk，累计5→8→11...成立；长seed每次>=8词，known/missing均记录。接受的supported步骤共168条引文，已过原文匹配。未发生reintegrate，说明区分状态的执行路径已实现，但本轮不能声称模型真正识别了整合矛盾。

## 为什么退化

41协议失败：34 quote not literal cited text；2 step status；其余JSON/断点/状态错误。即使统一空白，模型仍常改写措辞、引错段落、拼接非连续文字；严格引文约束使不少可回答题被保守拒答。原文存在不证明关系蕴含，引用数量也不证明绑定正确。此实验验证“强制原文依据”并没有自动保证质量，而带来很高协议负担。

提示词仍含原旧few-shot再追加override，存在schema新旧示例不一致，是可定位的提示设计缺陷；后续应整体重写为单一引文schema示例，而不是继续放宽原文验证。当前不根据Gold对特定题作修复，不能称已保质。

## 资源与选择

R3 token398633比旧强制655649少39.20%，但比direct多3.29倍；其质量远低于direct，selection=reject，不替换champion。不把省token作为成功。Native内部fact-rerank/embedding未完整并入该token；judge另计。v1/v2/v4均有独立外部judge，v2两次断连不确定请求归档后显式恢复，可能有服务端重复计费，不能用成功usage冒充总账单。

## 验证与产物

5项针对性测试通过：引文schema、真实quote单次成功、未见3篇增长、非原文拒绝、空白规范；旧11项测试继续保留。机器trace位于experiment/experiment_results/joint-chain-repair-R3-20261018-v4/smoke-100；语义位于semantic-metrics-v2/joint-chain-repair-R3-20261018-v4-smoke-100。100题真实对比已完成，协议/质量验收未达标；后续新候选须固定前缀重新验证，不自动full。

## v5统一schema最终补充

修复提示词旧fewshot冲突，freeze71e5d2e，重新固定1/100+裁判完成。100条保存，无缺失，75answered/22protocol_error/3duplicate_seed。EM52 vsdirect58；共同98语义70.9184 vsdirect81.2959（-10.3775pp）；token349686/calls162/24次补检索/FCR90%。24次补检索逐次验证严格新增3条、累计5+3t，253个supported引文在解析器内原文匹配通过。无reintegrate实际触发，路径实现不能冒充模型识别成功。

比v4语义显著恢复但仍低于direct。22协议错误中16原文不匹配、5状态、1JSON。已经排除双schema和空白实现缺陷；进一步允许语义改写而非原文会违背本轮原文依据要求，因此不继续放宽。长seed和新增3条不保证证据关系正确。最终selection reject/notpromote，不full，旧质量champion保留。这是完整实际对比后的负结果，不能声称成功保质。

v5产物路径将上面的v4替换v5，另有mechanism-audit.json；语义公共owner同v5。新模块不覆盖旧DSRR或R2。后续若采用“选原文句子编号→程序回填原文”减少抄写错误，需新的明确输出协议和候选验证，不在本轮偷偷改变用户要求。
