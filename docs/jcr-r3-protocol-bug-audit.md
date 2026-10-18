# R3大幅下降：协议与代码缺陷专项审计

## 已验证结论

**下降很大一部分来自协议拒绝/实现设计缺陷，不能直接称新推理策略质量低。** 离线读取最终v5的100条items、protocol_failure原响应，未调用模型、未改原Gold或成绩。

22条protocol_error：16引文非原文连续子串、5 Step.status=reintegrate被拒绝、1多余JSON右括号。22条中15条原响应含省略号；19条在R2为answered。最关键：22条被记Unknown的原始最终答案中，**14条按原EM规则本来精确正确**。若只为诊断恢复这14个原答案，EM52将变为66；这是14pp的协议损失上界观察，不是可发布的新实验成绩，因为其链/引文尚未满足约定，不能事后剥离验证提升指标。

## 原因拆分

1. **引文协议过于脆弱**：用户要求“原文怎么说”，实现选择严格连续子串。模型常用“前半句...后半句”或略去括号，用省略号缩短，而程序当作伪造原文。部分确实有错误词/错误段落，不能全部放行。提示词虽然要求连续原文，但仅靠追加规则不能确保可靠抄写。此处是协议表达与模型行为不匹配，不是PPR召回问题。
2. **状态枚举命名冲突**：全局Status允许reintegrate，Step却只允许supported/missing/blocked/conflict。模型把reintegrate填到Step3，即使最终答案正确也失败。5例，其中有正确的French Open/No/Teach the Controversy。不能笼统称模型推理失败；应隔离repair_action与step support状态，并为纠正分支写完整示例。
3. **成功字段误导**：外层item.status=success、summary failed=0代表文件处理结束，而内部result.status=protocol_error。这会使运行审计误称“100题成功”。必须分离execution completed、protocol valid、answered，而非一个success概念。
4. **重整合路径未被实际验证**：v5 reintegrations=0；只有分支代码和语法测试，不证明模型能正确选择该分支。这是验收缺口。
5. **更早实际代码bug**：v1新增quote后第二层step字段集合未更新，100题全拒；已修。v2空白逐字差异误拒，已规范空白；v3截断绕过统一恢复，已修。旧运行不可用作方法比较，相关费用已保留。

## 原响应直接证据

- 5a821191... 最终YouTube；引文含“album... by”，非连续字符串→Unknown。
- 5abe689a... 两侧French Open，最后French Open；Step3填reintegrate→Unknown。
- 5ae53903... 两侧城市层级正确，最后No；Step3填reintegrate→Unknown。
- 5ae657d5... 最后81,000；Step2多一个右括号→Unknown。

也存在真正推理错误：音乐动作题编造引文，年龄题最后选年轻人。不能因14题原答案正确就认为所有协议检查多余或全部通过。

## 推荐修复（本次仅审计未实施）

A. 将context切为稳定编号的原文句/短span，模型输出span IDs，程序回填原文quote。这样仍输出每步原文依据，但不依赖模型逐字抄写；必须征得输出协议变更确认，不静默丢掉依据。
B. 全局repair_action与Step支持状态分离，示例统一覆盖retrieval/reintegrate/protocol修复。
C. 原始模型输出、解析规范化、引用映射、原文验证分层；只对无语义风险的格式修复处理，不模糊匹配事实，不依据Gold接纳答案。
D. 外层逐题写completed/answer_status/protocol_valid，汇总显式报告protocol_failure，禁止failed0掩盖22题。

## 审计产物

experiment/experiment_results/joint-chain-repair-R3-20261018-v5/smoke-100/protocol-cause-audit.json含22题原输出、拒绝原因、原最终答案EM（仅离线诊断）。无需新模型费用。结论：当前52%EM/70.92%语义衡量的是**包含高比例协议失败的系统**，不是一个协议正确实现后的纯推理能力；应先修协议，不能继续仅调召回或推理prompt。
