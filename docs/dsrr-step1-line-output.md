# DSRR逐步修复：第一步固定字段按行输出

状态：实现+模型无关测试；尚未在线验证，不恢复full。rollback6687263，tag baseline-before-dsrr-line-output-20261017。

旧SequentialRescue新增output_protocol=json/lines_v1。默认构造保留json确保历史调用语义，标准BaseConfig.rescue_output_protocol默认lines_v1，经HippoRescueAdapter传入。历史冻结实验runner显式独立callback仍JSON，未迁移或复用其结果作为新协议结果；下一步需新owner的协议对照runner，不能直接重启旧full宣称生效。

回答3行：
```
Answer: Paris
Answerable: yes
Evidence: chunk-...
```
拒答：
```
Answer: Unknown
Answerable: no
Evidence: none
```
否定答案：Answer: No / Answerable: yes，不把No当拒答。
检索seed仅Query: ...一行。模型响应不要求JSON/不发送response_format。已有离线Array继续读取；legacy在线分解路径暂保留JSON兼容，仅历史兼容，不用于新离线协议验证。

固定字段数/顺序，大小写和空白容忍；拒绝额外解释/代码块/重复字段/未知枚举/缺值/思考文本；最长40词/512字符。引用去重、上下文归属继续验证。length截断即失败，不解析半截内容；不自动repair、不增加调用。存储结果/trace仍JSON，输入context当前仍JSON编码（用户要求简化的是模型输出）；内部schema不发给行协议模型。

改动仅输出协议+transport adapter+显式配置，无budget/seed逻辑/route/工作集变化，避免混杂。原始响应保留line_protocol_rejected事件。selection hold，质量未知。

下一步：建立独立owner固定上下文的Answer: direct / lines direct / lines chain对照，canonical1→10→100，输出所有质量/证据/资源/协议指标；不调用DeepSeek、不重复分解。之后再按修复方案单独做预算fallback、重复seed、最终整合，不整包加入新版模块。
