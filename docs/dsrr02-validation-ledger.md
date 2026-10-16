# DSRR02整体候选验证与旧实验状态

用户要求先汇总旧后台指标，再测试本次优化完整DSRR；不拆内部补丁收益。rollback b3c6150，实现freeze e7a9d5d，编排47ad83d/7fdf56a；未改正在执行DP02核心源码或模型参数。

## 旧DP02不是三集完成

本次检查发现旧任务仍在运行，随后SiliconFlow503停止在2Wiki80成功（5个外部started状态不确定）；Hotpot100完整，MuSiQue仍原10。未知请求不自动重试/重复计费；原270授权余额与失败记录仍留。无完整summary100就不报告对应100结果。
Hotpot100：旧完整DSRR(rescue3) EM64/F1 76.6488，相同逐步无补检索rescue0 63/75.6488，FCR92→96，26轮补检索。它只有rescue开关比较，不是完整组件off。对NR01-r2 Qwen分解旧完整63/75.9405，当前+1EM/+0.708pp F1；planner+prompt同时改变和后端波动不独立归因。
旧2Wiki10完整80/80，MuSiQue10完整30/37.5；2Wiki80成功只是部分运行，不当100指标。旧汇总保存在DSRR02/PREVIOUS_METRICS.md和previous-metrics.json。

## 新DSRR02候选

内部整体加入resolved_question/历史绑定字面检查、结构化失败类型、检索新增标题/ID反馈及search/recheck/stop。固定最多3搜索/step、最多一次recheck，明确停止；不是多个新功能贡献。源src/hipporag/dsrr.py独立，未替换旧qa_rescue以免污染旧实验。
新runner off=同初始Native15/Dense5 Native-only SEF证据的单次结构化QA；on=完整DSRR02；同时仅开发对照旧DSRR。DeepSeek旧计划精确缓存复用、零新外部请求；QA/路由/resolve全部Qwen本机，全部context仍输入。一个read-only索引实例/集、workers5、三集串行。25相关单测通过。

## 三集10完整结果

| 数据集 | 单次QA(off) EM/F1 | 旧完整DSRR EM/F1 | 新完整DSRR EM/F1 | 新-旧F1 pp |
|---|---|---|---|---|
| Hotpot | 50/65.67 | 50/68.67 | 50/68.67 | 0 |
| 2Wiki | 80/80 | 80/80 | 90/90 | +10 |
| MuSiQue | 20/20 | 30/37.5 | 20/27.5 | -10 |

不是跨集稳定提升：2Wiki小样本正信号、MuSiQue相对旧版本退化，Hotpot不变。新相对off F1为+3/+10/+7.5，但10题不显著性/泛化保证。off提示不同于历史单次QA，公平口径限制写明。
新10题unique本机请求H54/W62/M54，总170，usage535515tokens（H152109/W195035/M188371），不含未完成100已执行额外请求；缓存planner调用不计新外部但不能当部署免费。内部动作诊断见REPORT，不列补丁独立收益。

## 新Hotpot100中断

10通过后自动扩100，39success但无summary100。模型在冲突时返回answerable=false且answer='no'，违反拒答answer=null约束，ProtocolError终止；原响应保留，未当正确答案/缺证据继续执行。失败ID5ae5390355429960a22e0271。不能把39题当100或仅按已完成题推广。没有继续调整测试gold/参数或放宽语义规则。
2Wiki/MuSiQue各完成10；旧同size100尚缺，为保持同阶段旧新整体比较不自动扩它们。selection hold_not_promote，不更新论文、不full。

## 下一步

先明确处理矛盾输出的协议：保守以answerable=false为准丢弃其answer并记录contradictory_abstention，或用支持条件schema约束false分支answer必须null。两者都不能把'no'偷当答案。需新源冻结/同首题门禁并单独记录历史成功重用政策。
若要补齐旧DP02外部503的5未知请求，先获明确重试授权，原记录保存；后续新模型调用不得默默计为未发。当前所有新DSRR测试零新DeepSeek，未用测试gold修问题。
报告目录experiment/experiment_results/diagnosis/DSRR02/REPORT.md、audit.json、PREVIOUS_METRICS.md；日志各dataset-size。整体补丁收益不拆分，执行诊断保留。
