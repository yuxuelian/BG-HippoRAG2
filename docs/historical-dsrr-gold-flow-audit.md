# 归档DSRR实际Gold数据流核查

范围：6559280冻结的conditional-dcd-sef-direct-first三数据集smoke100-v1；2026-10-18按新Gold数据流协议核查。无模型调用、不改原始输出。

## 证据

1. 冻结runner第75–77行加载完整plan，但仅把decomposed_questions放入prepared；id/question用于一致性检查。answers/official_evidence不传给SequentialRescue。
2. 历史decompose_questions.py调用decomposition_messages(q)，而非整条记录。逐条追踪本轮300个计划的decomposition_metadata.source，全部有保存的请求和响应；用户请求为question JSON或固定few-shot模板末尾Original question(JSON)，问题均与记录一致，响应subquestions与使用的数组完全一致。模板含固定示例，不含本题上下文/Gold标注。
3. 实际QA/seed/fallback请求：Hotpot202、MuSiQue1147、2Wiki304，共1653份。结构化输入仅original_question/current_question/completed_qa/context_all及previous_seeds/retrieval_feedback/unresolved_question，没有答案标签、官方证据等Gold字段。段落原文包含答案不算泄漏。
4. 冻结qa_rescue.py只接收问题、Passage列表、分解数组；检索由模型seed触发，拒答/停止由模型结果和预算控制。没有Gold字段读取路径；fallback使用当前证据，不读取baseline/gold答案。
5. 冻结runner在所有arm工作完成且runtime关闭后才读取answers/official_evidence计算指标；这些指标不反馈给本轮推理。
6. 三数据集C000/C001共300对，初始上下文ID逐题相同。该核验只确认DSRR对照的初始上下文，不代表整个实验公平性全部认证。

## 判定

在上述冻结runner、DSRR执行链、分解来源和保存请求范围内：**允许加载；未发现Gold进入模型输入或影响运行决策，数据流隔离核查通过**。撤销仅因加载Gold而否定本轮单DSRR收益的理由。单DSRR +2.67/+3.00/+2.27pp F1可作为该固定100题历史比较报告，不能称独立full验证或自动晋升champion。

限制：本次不是从零重建索引、历史Native/SEF/Dense候选的全流程审计，不证明训练数据无污染或所有历史服务内部无泄漏；结构化字段扫描不是独立的完备证明，结论联合冻结源码路径、计划来源和实际请求。Native Top-x不等长缺陷仍独立保留。未新增显著性检验，未核实跨候选开发/选择偏差，不恢复原报告“稳定显著”的整体结论。

可复现检查：experiment/experiment_script/ablation/ABL02-dsrr-only/audit_historical_gold_flow.py。
机器产物：experiment/experiment_results/ablation/ABL02-dsrr-only/historical-gold-data-flow-audit.json（含系统提示原文、字段计数、问题与分解响应一致性和异常列表；三集issues均为空）。
