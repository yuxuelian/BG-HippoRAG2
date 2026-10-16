# DSRR02-r1矛盾拒答修复与验证

rollback f5756db，freeze85bbc48；用户同意先修再验证。唯一算法修复answerable=false时丢弃非空answer并记contradictory_abstention，raw response不变；不把no当答案/成功历史。26相关测试通过，单测检查丢弃/原文保留/回退。
新owner experiment/experiment_results/diagnosis/DSRR02-r1；旧DSRR02全部保留。原成功H39/W10/M10经源码仅补丁差异、语义contract相同且success中无矛盾输出核验复用；非成功题相同payload已响应/成功检索可复用，不重复已完成请求。零新DeepSeek。

## 完整可用阶段

| 数据集 | n | 单次QA off EM/F1 | DSRR-r1 on EM/F1 | 旧完整DP02同样本 EM/F1 |
|---|---:|---|---|---|
| Hotpot | 100 | 60/72.5738 | 59/71.2738 | 64/76.6488 |
| 2Wiki | 10 | 80/80 | 90/90 | 80/80 |
| MuSiQue | 10 | 20/20 | 20/27.5 | 30/37.5 |

Hotpot100相对off EM-1/F1-1.3pp，相对旧DSRR EM-5/F1-5.375pp。新版本未进一步提升，不推荐替换旧完整版本，selection hold/reject当前质量候选，不能把decision=passed称有效（它仅未越过-2pp F1/-5pp EM预声明门槛）。两个其他数据集10题不与Hotpot100混合外推。
Hotpot内部诊断（不是补丁收益消融）：search2/recheck21/stop11，解析改变22次；77完成，23 fallback，其中recheck_unavailable8/route_stop11/question_inconsistent2/invalid plan2。原完整DP02 Hotpot26轮搜索，新仅2轮，执行明显更保守；不能因减少重复seed认为优化成功。修正矛盾拒答事件1次，已越过原中断题。
2Wiki/MuSiQue旧DP02无100完成阶段，且外部503留下5不确定请求，本轮只重算继承10题，未擅自新发/重试DeepSeek。

## 成本与审计

本轮新增Qwen334次/857277tokens（input833598/output23679），均Hotpot未完成后缀；原39+10+10成功item继承成本不记本轮0成本伪称部署免费，另引用旧ledger。完整事件保留上下文/历史/引用与source fingerprint，报告DSRR02-r1/REPORT.md和audit.json。无新HTTP协议错误、未修改检索/模型/数据索引/论文，无full。

下一建议不是再放宽输出规则：当前协议可执行但路由选择过于保守、recheck重复被停止，需要在独立开发样例检查何时search与支持不足；若再优化，仍作为完整DSRR新候选统一评价，保留旧版本champion，不拆内部贡献。不按当前测试gold直接修答案。
