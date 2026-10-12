# 去重full结果与SEF HTTP性能审计

##30条件离线汇总

30_collect_unique_configurations.py核验三数据集x10配置，每组1000，按canonical IDs、fingerprint、候选配对、相同条数、冻结生成配置/文本、无未解决失败及EM/F1重算一致性汇总。

来源：`experiment/sef-budget-controls/results/unique-configurations-audit-v1/`。30000条为指定去重条件的数据行数，不是本轮新增调用数（新增0）。不将主2x2和预算中的重复参考平均成一行。

| 数据集 | Native Dense-SEF F1 | 同数量Native Top-x F1 | DCD Dense-SEF F1 | 同数量DCD Top-x F1 |
|---|---:|---:|---:|---:|
|HotpotQA|.7347|.7184|.7271|.7131|
|2Wiki|.6293|.6386|.6390|.6358|
|MuSiQue|.4256|.4320|.4281|.4226|

证据与质量收益不统一，不能称所有场景监督选取优于截断。Random通常保留更多context，不能只由它更高/相近的答案分数证明负例策略更好。批次revision不固定、两条条件兜底及历史失败token不完整均已记录。表中值为描述性均值，CI见summary，未宣布跨比较显著性/非劣性。

主2x2collector此前report文字残留step4200/tau.3；代码已改为读取各臂实际冻结YAML，并登记条件恢复数量，旧报告勿搬入论文。未修改原始实验输出。

## HTTP warm性能

独立启动既有Dense step2520服务（物理CUDA1），无其他实验客户端；服务与同卡QA模型共存，不是独占GPU性能。workers8，maxbatch10/100ms。顺序1题/10题/100题快照，分别13/135/1404段落请求，各另加1warmup。无QA，完成后关闭本次所属服务。

100题快照：1404已测请求+1warmup，wall25.9145s，吞吐54.1782段落请求/s，mean147.21ms、p50144.04ms、p95171.90ms。观测batch delta178包含warmup；每请求身份/模型已校验，服务真实batch计数有变化。这是warm HTTP（含queue/transport），不是cold-load、题目端到端延迟或RAG加速。

结果：`experiment/sef-budget-controls/results/sef-http-acceptance-v1/smoke-100/summary.json`及requests.jsonl；小规模结果保留同根smoke1/10。全部1555次评分请求（测量1552+3warmup），失败0。EM/F1/证据指标N/A（过滤性能测试，不生成、不评价标签质量）。

## 尚待

真实pipeline/cold状态测试未运行；敏感性smoke10质量下降分支仍hold，不扩大；外部baseline身份待核验。论文需以完整审计结果回填，不能继续使用100题阶段性表代表full。
