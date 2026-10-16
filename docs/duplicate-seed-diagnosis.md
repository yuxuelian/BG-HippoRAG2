# NR01-r2重复查询种子诊断登记

baseline0b7c08b；本次只离线读三集100已有events/requests，零模型调用、不改策略。
重复停止H17/W22/M41，共80题；最后检索仍新增段落13/21/39，共73题；最终原题FCR完整15/22/18，共55题；最终EM正确7/2/4（包含fallback，不算当前子问题成功）。全部在失败子问题用满3次检索前提前停止。
seed缺显式retrieval_feedback和failure_reason（80/80均无）；只有context全文+previous seeds，状态未直接告诉query generator上轮找到了什么/仍缺什么。重复不是全部由无新增检索导致。
典型：Retro Gamer杂志已找到January2004，但失败子问题误把Get Cape. Wear Cape. Fly当杂志；Cochise death state误解成州别称；J.J. Madan父亲原文已有但reader拒答且seed问出生地；work at过度具体化为current employer。仅改query表述不能解决错误子问题/中间实体/证据利用。
建议单因素优先：结构化失败类型/检索反馈＋有依据resolved subquestion，再独立验证novelty-aware候选。保持search每轮一seed，支持recheck/stop，重复最多一次预算内再生成不是无限重试。不能只调temperature/删除重复stop制造更高召回成本。
完整报告`experiment/experiment_results/diagnosis/NR01-r2/seed-diagnosis/REPORT.md`，统计/案例`diagnostics.json`；可复核脚本`experiment/experiment_script/diagnosis/NR01-r2/diagnose_seeds.py`。未新训练/修改索引/调整测试gold/更新论文。
