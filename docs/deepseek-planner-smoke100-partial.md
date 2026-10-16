# DP02 smoke100中断统计登记

用户请求统计数据；本次离线零新调用。队列非正常完成：Hotpot第53个canonical ID 5ae1ee6d5542997283cd22fd，DeepSeek仅输出1个子问题违反2–4约束，ProtocolError终止；其他inflight worker完成，54success但仅连续前52题。两其他集仍原10题，均无summary-100，不能当通过smoke100。
成功样本描述：Hotpot54 rescue0 EM59.26/F1 73.50→rescue3 61.11/75.35，ER95.37→98.15/FCR92.59→98.15，16救援轮；2Wiki10两arm80/80；MuSiQue10 20/27.5→30/37.5。部分完成偏差，不推广或对比全量。
本次smoke100新DeepSeek45请求均responded，usage17273（prompt15495/output1778），270批准余额225，未重试或超预算。DP02所有本机生成（含前缀和未成功题已响应）317请求，usage936897（input920081/output16816）。planner旧超时重试账本仍分开保留。
脚本diagnosis/DP02/summarize_partial.py，输出DP02/partial-smoke100-statistics/REPORT.md及statistics.json；完整missing IDs/plan违规/分支完成数保留。建议未来显式支持单跳direct路径或一次有预算结构修复，不复制子问题凑数量、不跳过难题假装100完成。此次只统计，未改策略/论文、未启动模型。
