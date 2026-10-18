# JCR-R4协议修复后重比较

## 修复范围

rollback7b2e882。原文引证改稳定span ID选择，程序回填原文；保持逐Step子答案，FinalAnswer最后。统一span/passage引用，模型使用span作为FinalEvidence时确定映射所属passage；原文对象仅精确匹配允许。未知引用不接纳。所有fewshot统一span字符串，消除旧quote示例冲突。输入文本只发送一次，不再完整段落+span重复。summary.failed显式统计protocol_error，不再用文件完整掩盖失败。旧DSRR、baseline、Gold不改。

版本过程：v1重复原文导致预算超限；v2 quote示例残留全拒绝；v3/v4引用命名空间兼容不全。均保留产物，不声称有效质量证据。最终freeze aeb830a（引擎含c0f87d4/19cf73e/14553ee修复），v5固定smoke1→100和语义评价完成。16测试通过；最终机制审计100items/13次严格新增3篇/331条程序回填原文span。旧DSRR未改。

## 最终对比

HotpotQA100，生成worker10，judge1（因外部连续断连降压）。baseline及已有语义只读复用。EM与资源100题；语义共同97题，统一排除Gold冲突，不更改评分或补判为正确。

| 指标 | direct复用 | 修复前R3-v5 | R4-v5 |
|---|---:|---:|---:|
|EM%|58|52|57|
|总token|121043|349686|303015|
|calls|100|162|123|
|protocol_error|0|22|6|
|FCR%|78|90|87|

R4共同97语义80.9278%，direct81.1031%，差-.1753pp。R3旧98题语义70.9184与此97题不直接横比；EM、协议数可按相同100题比较。原文span解析故障大幅减轻，EM+5pp、protocol22→6，但没有确认语义超越direct。R4 token比direct2.50倍、比旧强制655649省53.78%。不主张端到端费用节省：Native内部fact/embedding未完整计入，初始检索回放。

94 answered/6 protocol_error；6题原因4line count、1blocked breakpoint、1seed少于8词。原文抄写/未知span不再是最终失败原因，说明主要目标bug已消除；剩余协议格式仍需后续独立候选，不视为全部问题修好。answered不等于语义正确，保留失败Unknown分母。

外部服务故障：R4-v4本机生成88条后连接中断、tokenizer缺失，用户恢复后继续12条，不重跑成功；v5裁判断连后保留79条继续21。成功用量与不确定请求单独保存，不把不确定计费当零。历史v2/v3等失败版本裁判也曾产生费用，未混入v5方法成本，不隐瞒。

## 选择

hold，不晋升、不full。修复后实验已经重新对比，证实此前降分很大一部分源于协议；但当前仍有6%协议失败、EM低direct1pp、语义持平略低，不能声称质量优化成功或原理无效。下一步可独立验证实际n行约束/长seed生成容错，但不能基于Gold接纳错误链。

产物experiment/experiment_results/joint-chain-repair-R4-spans-20261018-v5/smoke-100/summary-100.json、repair-audit.json、JOINT/items及requests；语义semantic-metrics-v2/joint-chain-repair-R4-spans-20261018-v5-smoke-100/。所有runtime结果不提交Git。
