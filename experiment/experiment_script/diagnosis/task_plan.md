# D01诊断任务计划

rollback基线e36d39f；保留用户所有未提交改动。只提交diagnosis源脚本/协议，不提交结果、原始响应、日志、缓存。

- [complete] 协议、7条件、模型身份、资源与调用预算登记
- [in_progress] 实现与preflight，冻结source-only候选
- [pending] canonical smoke1→10，逐题审计；达标条件自动100
- [pending] 汇总报告，等待full授权

首次无模型preflight发现corpus文本与索引存储的少数hash不一致：改为只读取封存parquet的hash_id/content两列，按原实验text_sha256严格核验。不载入embedding列、图或RAG模型；不修共享语料，不绕过缺失ID。
