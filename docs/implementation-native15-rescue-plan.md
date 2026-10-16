# Native15/Dense5与失败补检索实施计划

rollback_baseline: ad2b4ac1aae399bfaf8799e7f05fee7f34655e84
rollback_tag: baseline-before-native15-rescue-20261016T110214Z
冻结源码及需求，未把无关删除/脚本修改/运行产物混入tag；这些工作树状态原样保留。

采用需求建议默认：每失败子问题3次补检索（初答另计）、同seed两路5/5、证据累积，Dense全保留优先于Native过滤，补检索0次SEF；耗尽后原题/累计上下文一次fallback，仍不可答Unknown。重复seed停止，零新增仍重试且可生成不同seed。总预算/输入窗口可配置，超预算不裁剪。
新流程明确启用开关，旧rag_qa默认路径兼容；新核心API与CLI共享同实现，Native默认15/Dense5/raw30，上限30/10，Dense=0允许显式消融。历史实验snapshot/config不改语义。

- [complete] 共享候选选择、逐步QA/seed/rescue状态机与配置/CLI接线
- [complete] 28聚焦测试、33回归、6索引状态测试通过；fake服务完整集成/CLI help/AST检查通过
- [complete] 文档/实现源码冻结与交付准备；在线1/10/100质量门禁尚未执行

既有测试限制：系统Python torch因ncclCommResume符号缺失不能收集test_regressions；改dcf-rag环境unittest完成33项。test_rerank.py已有1失败（未初始化DSPyFilter缺last_usage），冻结基线rerank.py:143同代码，本次未改。
实际模型/API调用0，无数据/索引改动。性能/EM/F1尚无新结果，candidate hold待线上门禁。

不加载权重、不调用真实QA、不重建索引、不自动full或更新论文。
