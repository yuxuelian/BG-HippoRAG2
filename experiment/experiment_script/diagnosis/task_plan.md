# D01诊断任务计划

rollback基线e36d39f；保留用户所有未提交改动。只提交diagnosis源脚本/协议，不提交结果、原始响应、日志、缓存。

- [complete] 协议、7条件、模型身份、资源与调用预算登记
- [complete] 实现与preflight，冻结source-only候选cb23fd9
- [complete] canonical smoke1→10，逐题审计；达标条件自动100
- [complete] 汇总100题报告并获得用户full授权
- [in_progress] 全部三集7条件1000题描述性比较，包含已退化条件；复用成功前缀
- [pending] 全量计数/指标/调用审计与完整矩阵报告

用户明确授权：“全部允许 放心执行”“将已知退化条件也纳入全量描述性比较 得到更完整的跨数据集诊断矩阵”。本轮回滚基线cb23fd9。新增编排版本不改选择/生成/评分；保持原成功item指纹，逐字段核验旧contract，执行源码和授权另记full-execution.json，原scripts与结果不覆盖。最多17010个未完成新QA条件（精确payload复用可减少）+17010受限恢复，5760剩余rerank；均loopback，默认workers5，数据集串行。

结果：所有三集7条件完成smoke1/10；Hotpot仅protected-only达100、2Wiki native-matched/interleave达100、MuSiQue全部6新条件达100。门禁退化条件保留10题结果，不改参数、不换样本。实际QA933、reranker240次，均本机loopback；无失败/重复/恢复请求，无新SEF调用。输出REPORT.md与regression-audit.json见experiment/experiment_results/diagnosis/D01。

首次无模型preflight发现corpus文本与索引存储的少数hash不一致：改为只读取封存parquet的hash_id/content两列，按原实验text_sha256严格核验。不载入embedding列、图或RAG模型；不修共享语料，不绕过缺失ID。
