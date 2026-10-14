# 新SEF阈值开发smoke100审计

## 范围与冻结

source54e273b，rollback36316d2。用户批准继续阈值开发，不运行纯DCD实验、不用最终3000题调参。本轮使用此前注册的100个v4验证问题，34Hotpot/33 2Wiki/33MuSiQue，固定首题/10/100，读保存的step1742分类概率，不加载SEF权重/不推理分类器/不检索。模型与候选来源按构造验证pair池，而不是实际Native20检索。原失败实验保留，新输出experiment/experiment_results/sef-threshold-development-repair01。

## 修复

- budget输出改experiment_results，ModernBERT服务默认batch4并返回max_length/model_type，路径规范化；25默认endpoint校验修复。
- 阈值目录6位小数，.003/.009不冲突；31新归属校验（历史总控仍不宜直接执行）。
- 40本实验专用队列只运行Dense/Random四tau，模型请求前preflight；请求fsync记账、成功item原子恢复、1→10→100不重复成功ID。
- 相同冻结请求payload跨同模型阈值复用一次响应，不以挑答案方式复用；候选/问题/文本身份及最终holdout排除核查通过。
- 4个纯逻辑单元测试通过、py_compile/diff检查通过。其他用户.gitignore及organized目录迁移/旧budget目录删除不提交或撤销。

## 结果（100题各条件）

| 模型 | tau | EM% | F1% | 上下文删除% | E-R% | FCR% | 独立QA调用 | 相同输入复用 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Dense |0|71.00|77.590|0|100|100|100|0|
| Dense |.003|72.00|79.213|32.98|99.00|98.00|83|17|
| Dense |.009|73.00|80.213|35.92|99.00|98.00|10|90|
| Dense |.03|70.00|76.546|39.92|97.17|94.00|18|82|
| Random |0|75.00|84.064|0|100|100|100|0|
| Random |.2|81.00|89.313|48.53|100|100|99|1|
| Random |.569|79.00|87.313|49.37|99.25|98.00|4|96|
| Random |.85|79.00|87.313|49.79|99.25|98.00|2|98|

Dense .009在该dev池支配.003（更多删除且EM/F1更高），而.03压缩更高但相对tau0 EM下降1pp/F1下降1.04pp、覆盖也下降。Random .2比分别.569/.85的EM/F1高2pp、覆盖高，后两者多删不足1.3pp；tau.85在本小样本上与.569质量相同，压缩略高。

只作Pareto描述，未规定用户未批准的EM/F1容忍界限，不自动选择正式部署阈值。推荐下一步实际检索dev优先验证Dense.009和Random.2；保留相邻点，不从本小样本认定全局最优。

## 审计

8条件×100结果800/800，fail0/duplicate0，无空集回退；固定问题顺序核验。请求账本416 started/416 responded，均HTTP200，剩384 condition复制相同payload成功响应；prompt249471/completion3453/total252924 tokens。全部localhost9999，模型名称验证正确、thinking两开关false；双GPU后端响应可能波动，未声称位级确定性。

每条有原始响应、选中候选IDs、输入hash、usage、分母；Gold及答案sidecar只在所有QA条件关闭后离线读取。报告Recall1/2/5、coverage5/full-support5、E-R/FCR，语义仅限人工构造候选pool。不能把弱负例删除等同人工真噪声删除、不能跨模型不同负例pool比较生产能力。

三阶段summary-1/10/100已写项目docs/rag-experiment-metrics-register.md；summary-100.json及requests.jsonl在新output目录。新总体选择状态hold_not_promoted。

## 剩余

1. 为训练来源的独立问题构建/审计真实Native20固定检索dev候选（与最终3000题隔离），再由两模型对相同候选评分，2048长度无静默截断。
2. 预先确定EM/F1容忍界限或用户接受Pareto选择；模型tau只能在dev冻结，最终测试不调参。
3. 完成该步骤才选正式tau、启动论文清单12核心SEF组与动态数量控制。固定DCD候选上的SEF主结果以后要更新，纯DCD覆盖/参数不重跑。

本轮没有启动正式full测试、未更改selected_sef_models.yaml中的.009/.569部署值、未更新论文数值或版本文字。
