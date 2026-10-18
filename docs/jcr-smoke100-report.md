# JCR行协议版实现与100题验收报告

## 完成范围

按joint-chain-repair-requirements-design.md第14节最新行协议实现：每轮所有子问题按Step逐行输出，FinalAnswer最后；user prompt_template、固定few-shot；初始Native5；每断点Native3；n+2补检索，全上下文累计去重；重复seed停止；无旧DSRR fallback。旧DSRR和direct基线及其裁判只读复用，未修改/重跑。

实现src/hipporag/joint_chain_repair.py，运行器experiment/experiment_script/ablation/ABL02-dsrr-only/run_joint_chain.py。冻结3294ae2，测试11项通过（预算n1–4、成功1调用、重复seed、错误引用/断点、输入、一次恢复失败保守Unknown、FinalAnswer末行）。

## 实际结果

HotpotQA固定前100，peak10，100条均保存，0missing/duplicate；**不是0协议失败**。89 answered、7 duplicate_seed、4 protocol_error。4题协议失败在一次恢复后保守Unknown，计入分母，不冒充有效回答。共122模型调用=114联合判断+8协议恢复，14轮Native3补检索。初始100对Native5与direct逐题一致，100题预算逐条验证通过。

| 指标 | direct复用 | 旧强制DSRR复用 | JCR |
|---|---:|---:|---:|
|EM%（100题）|58|62|58|
|语义得分%（共同96题）|81.4271|87.6771|82.2917|
|总token|121043|655649|229420|
|QA/seed/联合调用|100|429|122|
|最终完整Gold链FCR%|78|89|85|

JCR输入217730、输出11690，较旧总token省426229（65.0087%），相当direct1.8954倍；旧为5.4167倍。初始检索回放，补检索live；Native内部fact-rerank/embedding未完整计入此token，不能声称端到端费用下降65%。语义judge42次、token56858另列不计RAG。

语义统一排除所有arm冲突并集4题：5a7c22bb、5a879634、5ab997ad、5ac5632e（完整ID见机器审计），不改Gold。此前98/97题分数与本表不同是共同比较集变化，不是baseline重跑。原100正式语义均值仍未发布。与direct逐题9胜79平8负，+0.8646pp，paired bootstrap10000 seed42 CI[-7.2917,+9.0208]pp，不显著；与旧强制均值-5.3854pp。不能称保质成功。

## 失败与限制

v1/v2/v3分别遇未完成状态引用不空、步骤状态矛盾等严格协议错误，已保留历史产物。v3允许未完成保存有效引用但FinalAnswer仍null；v4一次协议恢复仍错则protocol_error/Unknown终止，未放宽supported/answered成功条件。这是公开的安全出口而非擦掉失败。提示词指令本身不能证明事实正确；缺事实却自报supported会导致过早answered或无效断点。

当前剩余缺陷：4%协议失败，7%重复seed，及原强制链语义增益未保持。故运行器summary的completed=100/failed=0只表示结果文件全部写完，不代表协议100%通过；本报告覆盖该易误解字段。必须读result.status。

验收判定：**hold / 不通过质量可靠性晋升**，不跑full、不替换旧DSRR。用户需求的独立机制已实现并实际比较，但质量目标未达成，不能保证方案已优于direct。下一候选应先修自报supported与缺失事实冲突、重复seed行为，另立假设/版本，不以Gold调具体测试题或继续扩大预算掩盖问题。

## 复现产物

runtime：experiment/experiment_results/joint-chain-repair-lines-20261018-v4/smoke-100/，summary-100.json、JOINT/items、traces、requests、retrieval、comparison-audit.json。
semantic：experiment/experiment_results/semantic-metrics-v2/joint-chain-repair-lines-20261018-v4-smoke-100/。
测试：PYTHONPATH=src python -m pytest -q tests/test_joint_chain_repair.py tests/test_joint_chain_repair_runtime_failures.py。

未提交数据/索引/结果/日志/密钥；其他会话progress.md/task_plan.md/findings.md/.pi不触碰。
