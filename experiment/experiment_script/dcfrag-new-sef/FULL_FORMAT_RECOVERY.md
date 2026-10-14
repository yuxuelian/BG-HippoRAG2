# 全量敏感性输出截断恢复

用户报告后台完成后实查发现protocol_failure，不是成功。baseline cfc5d69。HotpotDense score1000完成，4tau成功1000/1000/1000/504，summaryfull未生成。失败题5ae764a85542997b22f6a720/tau.03原QA finish length/completion2000，包含解释重复，不能把前面Answer当有效完成。

修复限定：正常prompt/预算/模型/候选/阈值不变；从saved请求响应读取，不重发原请求、不覆盖原响应；仅长度cap且Answer前缀允许一次既有结构恢复，原上下文原样、额外format指令、严格JSON answerable/answer、thinkingfalse/max2000不变。恢复失败停止，不递归重试/不挑最好答案。原+恢复usage均记录，成功item恢复，未知开始请求拒绝覆盖。

脚本43添加--resume-format-repair显式核验除了script hash其他contract完全一致，保留原fingerprint成功item，另记录source/protocol repair provenance，旧脚本备份在结果scripts/*.txt。这是格式路径修复，不改SEF/候选/普通QA语义。全量gate豁免按EXPERIMENT_LEDGER直接恢复，不再smoke；eligibility/schema/预算单元检查通过。

旧full-status备份，台账S01状态应从进行中更正为故障后恢复中；后续以实际full-status/summary为准。论文不修改，无DCD实验。
