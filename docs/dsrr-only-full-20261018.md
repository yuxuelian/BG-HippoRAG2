# 单DSRR full授权与冻结

用户在三集smoke100收益报告与Gold数据流核查后明确要求执行单DSRR full；依默认消融范围只启动HotpotQA canonical1000，C000直接QA/C001 direct-first DSRR。DCD/SEF关闭，初始同Native20历史快照；不是旧强制链full。rollback4814937。

沿用6559280/593版本同qa_rescue engine哈希、Qwen3.5-9B-AWQ-4bit loopback9999、非thinking、temperature0、answer/seed2000、input8000、window12288、max_calls40、每步3轮。分解1000现成、零新外部请求。不改核心实现。worker10；一Hotpot index实例，共享只读，arms串行。

前100每arm物理复制，逐文件hash验证，保留原fingerprint和来源；full manifest记录旧fingerprint兼容，后900新fingerprint。Native初始ID、prefix顺序、engine/model/body、历史sealed index指纹匹配；无匹配则停止。不重跑已完成H0前缀。新比较完整H0后900仅建立一次。

预算：后900 C000最多900 QA，C001最多900*40=36000 QA/seed；合计36900本机逻辑请求上限，无HTTP自动重试；DSRR内部图检索fact-rerank额外调用至多900*12=10800（1–4步每步3轮），另有embedding/reranker/tokenize，不冒充零。实际逐题usage/requests留存。本机服务身份漂移/输出协议/预算错误停止，保留成功记录。已知样本和算法不改，Gold只加载不影响决策，评分在推理完成后。

owner experiment/experiment_results/dsrr-only-direct-first-full-20261018-v1/full。源码本地复制执行，输出不进Git。延续初始检索回放+DSRR真实补检索，成本不当全部端到端。full成功后独立配对分析EM/F1/CI/win-tie-loss、证据、实际token/calls、fallback/触发及首100/后900稳定性；selection=hold，执行不等于收益稳定。
