# NR01在线Native15Dense5补检索验证
rollback9a8405c；候选9a8405c实现首次线上验证。仅建立独立runner，不改共享索引/历史结果/模型参数。
初始原问题真实Native15+全语料Dense30 rerank5，Native前5/Dense全部免SEF，仅Native独占尾部SEF(.009、step1742)。冻结本次初始pool，A=相同初始证据逐步QA rescue0，B=相同初始证据逐步QA rescue3。A/B完全同plan payload通过本次本地完整响应缓存复用；相同step完整messages也复用，不能按答案挑选。无baseline重跑旧Native5。
三集canonical1→10→100，workers5有界、dataset串行，一个read-only HippoRAG/数据集共享实例。索引以producer身份加载，QA/事实recognition运行切到当前Qwen模型；记录该跨producer已存在的协议限制，不更新seal。解析服务Qwen3.5-9B-AWQ-4bit loopback9999；精确tokenizer12030/tokenize；embedding12001/rerank12002。
SEF专属独立服务lazy load、idle120、batch10/wait100ms，CUDA1（启动前剩余4.6GB），ModernBERT step1742；client不加载权重。结果/logs只NR01。不得终止其他服务。
预算100prefix三集最多A 7+ B40=47调用/题（prompt完全相同复用减少），1/10最多1410生成请求，0外部API；embedding/graph recognition/rerank/SEF分开记录。SEF只有初始，rescue5/5 zero SEF。4000? 不人为改默认max40、input8000/window12288。
1接线不判质量；10对B-A F1<-2pp/EM<-5pp hold，不扩100；若补检索0激活则hold_no_rescue_activation，不用无激活声称测试过机制。通过自动100；full需明确新授权。gold仅所有运行完成后读。
- [in_progress] runner/服务预检及源码冻结
- [pending] smoke1并检查真实SEF/双通道/seed路径
- [pending] smoke10配对审计，协议失败修复同首题重启
