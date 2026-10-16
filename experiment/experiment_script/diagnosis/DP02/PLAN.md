# DP02：DeepSeek planner＋Qwen QA三集10题
rollback27ef278。用户对前述最多27次新外部DeepSeek调用及三集10题完整QA回复“继续”，授权限定该范围；复用DP01三集各首题3次、其余27次，绝不自动100。planner DeepSeek-V4.1-Flash/SiliconFlow，QA/seed/fallback仍本机Qwen。
初始候选精确复用NR01-r2的Native15/Dense5、Native-only SEF结果，index/runtime/原contract核验，相同初始pool而非重跑初始检索；补检索仍真实Native5+Dense5无SEF，数据集单索引进程workers5，三集串行。仅planner及其通用提示改变（无法把两者独立归因）。
基线NR01-r2使用旧Qwen提示，比较注明prompt混杂。两arm rescue0/3共享新DeepSeek计划；同payload响应本owner缓存。DP01首题prompt代码全文相同才复用，否则报错不偷增调用。
外部每题1次分解，request checkpoint started/responded、锁内全owner预算<=27，无重试/redirect；密钥只读.env，不能持久化/提交。planner不收context/history/gold。response usage分别列planner/Qwen。不加载权重，SEF初始快照复用0新SEF。
默认生成预算每题A7+B40<=47本机调用，3集10最多1410（缓存减少），新外部27。canonical1/10，质量/协议/分解语义审计，stop任何协议失败，不运行100/full。当前selection hold。
- [in_progress] runner/source freeze/服务预检
- [pending] 三集同首1/10真实QA，完整审计planner及错误传播
