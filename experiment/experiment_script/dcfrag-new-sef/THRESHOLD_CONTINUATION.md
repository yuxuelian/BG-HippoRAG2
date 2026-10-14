# 阈值开发继续协议

回滚基线36316d20a987c792638e88e1abd95816f5accd68。用户此前已批准阈值敏感性且排除纯DCD实验；本次“继续”执行修复与开发smoke1/10，不授权最终测试调参或直接full。

优先闭合已注册固定开发前缀：现有sef-threshold-development/inputs/runtime.json为100题验证pair池（34Hotpot/33 2Wiki/33MuSiQue），保持问题与顺序不变。两个模型目前各自负例池不同，因此只能解释为各自构造验证池的阈值风险检查，不能跨模型判断生产检索过滤优劣。结果不得直接作为最终最优阈值。

对候选0/.003/.009/.03（Dense）、0/.2/.569/.85（Random）做同模型同池QA，基准tau0。按1/10/100门禁；只要任一注册条件出现解析/身份/记账故障即停止；smoke10质量下降须逐题审计，未获明确数值容忍幅度不推广/擅自放宽。QA本机9999模型Qwen3.5-9B-AWQ-4bit/temperature0/max2000/two thinking flags false。model/backend preflight，5 workers，success item恢复，无自动请求重试。

新结果experiment/experiment_results/sef-threshold-development-repair01，旧失败结果保留。计划smoke1最多8次QA；smoke10累计最多80、复用首题；不同阈值相同payload只调用一次并明确标记复用，实际调用可更少。Gold/答案只在QA全部条件关闭后离线评分。读已保存分类概率，不加载模型或QA裁判。

仍须后续建立真实训练来源检索dev同一Native20池、用两模型重新评分，再冻结最终阈值；不能以本诊断代替该步骤。固定DCD池上的主结果以后必需，但本阈值队列不运行DCD参数或结构消融。

修复范围：废弃organized归属、endpoint默认校验、tau命名精度；40专用dev队列严格输出隔离、请求记录/恢复、per-item分母和offline证据指标。用户已有无关.gitignore/目录迁移工作保持，不暂存。
