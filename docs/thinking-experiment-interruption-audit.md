# thinking实验中断核验

用户询问后台是否完成。本次最终核验：无活动DSRR03进程；不是完成。DSRR03-think-r3 Hotpot100记录98success+2failed，2Wiki/MuSiQue0；无summary100。
成功98题描述性off EM57.14/F1 71.74，DSRR EM61.22/F1 75.11；仅成功子集，不是完整100，失败选择偏差不可忽略，不作显著性或论文结果。
两个失败为thinking budget耗尽content为空；随后runner汇总读started请求metadata报KeyError；之前r2汇总gold100/答案94长度错。这些统计缺陷不属于质量下降，但妨碍有效实验。offline-status/REPORT.md和statistics.json已重新统计不包含失败项质量、不伪造完整结果。
新增collect_status.py完全离线、零模型请求；按planner response文件出处分版本计数，继承success不重复计账；started无metadata的调用可能已计费，usage未知不记0。
此前在状态询问中连续重启多个版本并增加预算不够谨慎；停止继续重跑/加预算。已完成98题保留，后续仅修汇总/有效checkpoint后再在明确预算下处理2失败及其他数据集，不能再次从首题全部重新调用。未修改论文或认定组件已有效。
结果：experiment/experiment_results/diagnosis/DSRR03-think-r3/offline-status/REPORT.md。当前无后台实验运行。
