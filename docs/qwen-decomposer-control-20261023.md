# Qwen分解器控制设计

- 请求：论文待补实验与信息清单A1–A3/E1；三库各1000题，新增EGR(Qwen)行。
- 基线：现有sealed/full1000-three-datasets-v1各库Native5初始段落/答案，以及规范EGR DeepSeek最终答案。不得重跑H0或更改历史数据。
- 源回滚基线ca67a7853c1c4c76daad3d90f874b0fddf987c2e；外层d19e8d8。
- 初始候选输出：experiment/experiment_results/dense-egr/qwen-decomposer-control-20261023-v1（分解5条违反契约后停止，未进入smoke100 QA，不作为实验结果）。
- 当前候选输出：experiment/experiment_results/dense-egr/qwen-decomposer-control-20261023-v2，源冻结36d44d8，格式非法时一次显式修正，保留每次请求/响应/usage，仍失败则停止。固定原问题顺序和1–4子问题，不截断第五条，不依据Gold调整。
- 变量：问题分解改用本地Qwen3.5-9B-AWQ-4bit，temperature0，thinking=false，1024token；原问题唯一输入，1–4子问题与指代依赖。新提示采用明示标签纯文本契约，与历史DeepSeek缓存不保证逐字相同，因此定位为本地分解协议替换控制，不能声称严格仅模型权重变化。
- 其余：同ID/Native5初始上下文及初始答案、原生封存索引、生成模型、EGR k3/n+2、2000token与10288输入上限，沿用正式solver/verifier，不修改历史提示。
- 拓扑：三数据集顺序，单库单进程单只读索引，10worker有界队列；每题完成立即原子成功JSON。所有模型仅loopback，禁止外部DeepSeek请求。
- 调用上界：分解每题首次1次，格式不符至多1次协议恢复（smoke阶段每库至多202次；full复制100后每库新增至多1800次）；修复QA每题上限100次、检索过滤50次；实际会受Gate旁路显著缩减。首次缺字段/服务异常即停止，不编造分解、不无限重试。
- 标准门控：每库smoke1→smoke100（顺序）。报告三库100题结果，人工批准后copy成功前100题及plans到full，验证hash相同，执行余900题。
- Gold只用于独立score进程；运行用只含问题/Native5证据/冻结答案的投影，分解模型只见问题。
- 指标：EM/F1/E-R/FCR、初/终K、Recall1/2/5及FCR5、路由、调用与token；Qwen减DeepSeek配对bootstrap10000(seed42)。不在论文报告墙钟时间，不宣称完整端到端成本优势。
- 选择：本控制用于排查外部分解协议混杂，不依据Gold调整提示、默认参数或筛选题目；无论质量增减均如实回填。
