# JCR改进R1/R2与直接QA对比

## 实施与冻结

rollback82554c8；R1 freeze02c0be7：子答案字符串列表规范化为分号短字符串，只有非空答案和引用的Step answered同义状态映射supported，真实引用仍严格校验；模板明确n及具体Step编号。R2 freeze25dcb67继承R1：重复seed时一次完整联合重判/改写，仍保持n+2补检索上限，禁止无界seed循环。不修改旧DSRR、旧结果、Gold。

固定HotpotQA canonical前1→100，workers10/单只读索引，Native5同baseline。生成每个版本100/100条结果，语义siliconflow配置公共评分器，baseline及原JCR语义全只读复用。未跑full。

## 统一对比

EM/成本100题；语义所有组共同96题，冲突4题统一剔除，原评分不改，不发布100题正式均值。与历史97/98题分数不同由共同比较集引起。

| 配置 | EM% | 语义分% | 相对direct语义pp | token | calls | FCR% |
|---|---:|---:|---:|---:|---:|---:|
| direct复用 |58|81.4271|0|121043|100|78|
| 旧强制DSRR复用 |62|87.6771|+6.25|655649|429|89|
| 原JCR-v4复用 |58|82.2917|+.8646|229420|122|85|
| R1 |57|83.8542|+2.4271|230534|118|87|
| R2 |57|85.4167|+3.9896|243125|123|86|

R2相对原JCR语义+3.125pp，较direct+3.9896pp；token比原JCR增加5.97%，但比旧强制DSRR仍少62.9184%（少412524），约direct2.01倍。EM没有改善，仍比direct低1pp、比旧强制低5pp，不可宣称整体质量超越。

共同96题相对direct：原JCR9胜79平8负，R1 10/78/8，R2 11/78/7；bootstrap10000 seed42 R2 CI[-4.1667,+12.4898]pp，跨零，改善为诊断点估计非稳定显著。

## 机制与剩余问题

原JCR answered89/duplicate7/protocol4；R1 answered92/duplicate7/unresolved1/protocol0；R2 answered93/duplicate5/protocol2。R1减少协议误杀，R2重复停止7→5，但重判引入2条协议失败，质量和可靠性未完全解决。answered不是Gold认证正确。R2补检索14轮（R1为16），不能简单因停止少就说检索更多；有的重判直接作答，仍需逐题检查错误绑定。

R2语义请求遇3次RemoteProtocolError，逐题成功记录恢复，3个不确定请求保留归档后显式续发，可能服务端重复计费，未被计为0。先3workers后1worker续跑；同模型/prompt不变，不重跑生成或baseline。R1裁判43条、R2裁判43条（EM57）；裁判成本另存judge_usage，不入RAG费用。另有不确定调用，不用成功token和冒充全部裁判实际账单。

模型token不含全部Native内部fact-rerank/embedding，初始检索回放，不能声称端到端费用下降62.9%。格式和seed重判额外调用都在RAG usage中。所有最终短答案仍最后一行、全部Step先输出；未知引用和缺步骤成功仍不接受。

## 判定

R1/R2实现与100题比较完成，R2保留为hold的改进候选，不替换质量champion，不自动full。语义优于原JCR点估计，但EM、协议错误及统计区间仍不满足严格保质要求。下一单一假设可针对seed重判输出可靠性或事实/比较一致性验证，不能把这两项悄悄混为同一候选。

## 产物

runtime：experiment/experiment_results/joint-chain-repair-R{1,2}-20261018-v1/smoke-100/summary-100.json及JOINT/items/requests/traces；R2 comparison-audit.json。
judge：experiment/experiment_results/semantic-metrics-v2/joint-chain-repair-R{1,2}-20261018-v1-smoke-100/，成功100评分记录及summary/all-items，Gold冲突显式保留。
测试：现有11项通过；旧核心qa_rescue.py未改。所有运行输出不提交，其他会话工作文件不触碰。
