# Random-SEF 5+5保护full与表格补齐

rollback_baseline b51270aa5a170b0a4d06a0a57b7ae2e5019df57e。用户明确授权直接full运行Random5+5并补数据。three datasets canonical1000 each，human_authorized_gate_skip1/10/100。最多3000初次QA+3000次受限一次格式恢复，完全相同payload成功结果可去重，零新SEF API/权重加载。使用Random step1742/1:1/tau.2，Native5/Dense5并集保护，保护候选不分类。分数缓存sef-followup-full-01/<dataset>/dcd-random-sef核验checkpoint/weights/index/runtime/text/order/fingerprint。所有新输出owner sef-random-protected-full-01，不覆盖原run。

17源自已验证14，只换arm/cache/模型family，并扩大只读相同QA复用根包含protected Dense结果（仅完整payload相同可复用，SEF不同不是QA请求差异）。18串行三集5workers，成功items恢复；请求失败停止，不隐式无限重试。QA模型Qwen3.5-9B-AWQ-4bit localhost9999，temp0/max2000/thinkingfalse两旗标。

18完成后验证每arm1000unique success、contract fingerprint、保护key子集、原/恢复请求闭合；生成full-summary。仅精确替换父稿唯一未改动的Random5+5占位行，同时备份手稿到owner。若占位已被作者修改，标qa_complete_paper_row_changed_awaiting_manual_fill，不覆盖作者内容。不会自动改正文/CI/其他表格。新行prompt为最终成功响应输入token平均值，累计恢复成本分离。

所有结果待实际运行确认；不预设Random更优、不改阈值、不将本验证记作主模型自动推广。源码语法和无模型preflight后启动，历史源路径已更名，运行只使用独立owner副本。
