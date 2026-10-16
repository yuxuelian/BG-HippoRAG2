# 独立逐步问答SQ01-r1实验

用户委托：单独实验问题分解后全部context+累计历史问答逐步推进；此前hold/reject诊断方案全部删除。清理范围仅本轮diagnosis的D01–D04-r1及专属台账/根旧脚本，约1GB结果直接删除不归档；原DCD/SEF/共享数据索引/论文/冻结DCF baseline不动；Git历史仍可回滚。此后首轮SQ01因格式问题已删除，仅当前独立SQ01-r1保留。
rollback6271027；清理与初版freeze dd96a38，当前最小答案值协议freeze e6d84fd。源experiment/experiment_script/diagnosis/SQ01-r1；结果同路径experiment_results/diagnosis/SQ01-r1；champion不变，selection=hold待进一步授权验证，不表示拒绝当前独立实验。

## 协议

固定原DCF最终context all/原顺序，不检索不排序。仅问题生成2–4子问题，最后追加原问题。每步输入全部原段落+全部已完成question/answer/evidence_ids+当前问题，结构化最小答案值，历史是待核验而非gold，不输出思维链。每步引用有效ID（不等于蕴含证明）；不能作答停止并复用原答案，明记fallback。最终答案直接取最后原问题步骤，不再润色/事后裁剪。非thinking双false/Qwen3.5-9B-AWQ-4bit loopback9999/temp0，plan1000/step1000；每题最多6请求。无网络重试，HTTP/截断/结构错误停止。
三数据集canonical1→10→100，workers5有界队列，单数据集进程串行、只读hash_id/content列，无向量/图/模型权重加载。Gold全部生成后评分。已知测试反复暴露，属探索验证；不同最终提示/结构化解析是策略整体一部分，不能全部收益归分解。
初版最小值指令不足，模型输出长句导致EM/F1下降；r1明确目标类型和仅实体/日期/数字/YesNo，不基于gold修答案或parser；同首题重启。7项无模型单测通过。

## 三集100题

| 数据集 | 原EM/F1 | 逐步EM/F1 | ΔF1 pp | 完成/回退 | plan/step调用 |
|---|---|---|---|---|---|
| Hotpot | 66/79.6467 | 65/79.5039 | -0.1429 | 71/29 | 100/286 |
| 2Wiki | 62/68.6308 | 63/71.1238 | +2.4931 | 58/42 | 100/283 |
| MuSiQue | 27/38.2813 | 28/40.0656 | +1.7843 | 29/71 | 100/203 |

全部100/100，失败/重复0；成功prefix不重复调用。ER/FCR/Recall1/2/5/coverage/full5完全不变；每步上下文keys相同及历史等于前步成功结果核验通过。fallback未新作答，不是逐步完成。
配对bootstrap10000/seed42，F1 CI Hotpot[-.429,0]，2Wiki[-3.848,9.167]，MuSiQue[-2.600,6.401]；三集同指标Holm后F1 p均.8345，无显著提升，不能称等效。EM净-1/+1/+1题。2Wiki9题F1升/6降、MuSiQue7升/3降；收益混合实体绑定修正、比较和短答案格式。
Hotpot唯一分数损失Spain, Mexico, and France→Spain, Mexico, France。2Wiki存在比较方向错误/历史实体错误，也有原baseline误读被纠正；无子问题人工gold，不自动标记中间正确。

## 成本与结论

r1实际300plan+772step=1072次新本机调用；tokens2,222,397（prompt2,158,830/output63,567），0HTTP/恢复请求。原SQ01首轮额外30plan+83step已执行消耗，不因删除隐去；其质量不作r1结果。重复完整context带来显著输入成本。计划上限1800本机calls，实际1072。
当前100题提示2Wiki/MuSiQue均值正信号但小样本CI跨0，回退比例高；不晋升/不改论文/未full。若继续full需要用户明确批准范围。未来正信号需plan-only同context控制，区分分解与多调用/格式作用；不将当前探索样本当独立未见测试。
报告SQ01-r1/REPORT.md及PAIRED_STATISTICS.md；逐题完整context/history/答案贡献paired-audit-100.json，统计paired-statistics.json，调用原始payload/response按plan/step分目录。旧方案已删除不用于当前runtime。
