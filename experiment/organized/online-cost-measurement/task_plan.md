# 在线成本实测

基线8e0bd85c1f1b2b1dd64ce639a49807687d401053。只补Native Top5/Top20、DCD-All、DCD+Dense-SEF在线分阶段成本，不调阈值/模型或选择答案最优方案，不处理外部基线。

- [complete] 审查已有runner与服务：旧runner缺SEF独立计时，预先embedding计时遗漏，无法直接用于在线成本。
- [complete] 新增独立归属runner/scorer，真实在线计时、缓存关闭、逐题恢复、单数据集共享索引和5线程。
- [complete] 源码冻结a905629→修复03fb06e、preflight、Hotpot四臂smoke1/10。
- [blocked] smoke100/full：NativeTop20同题质量回归，SEF冷启动计时混入且工具超时中断账本，selection=hold；详见AUDIT.md。

固定设置：Qwen3.5-9B-AWQ-4bit，temperature0，max_tokens2000，两种thinking开关false；BGE-M3/重排均既有localhost服务；SEF训练2520步，tau.2，独立RPC懒加载/100ms或10请求动态批处理。

输入：shared/01_corpora/{dataset}/runtime.jsonl，固定前缀1/10/100；Gold仅评分阶段。数据集串行，不同arm串行；每进程一个共享只读HippoRAG，无整题锁。冷初始化不计请求延迟；模型热身单独记录。服务共享负载测量，不能声称独占GPU。

门禁：smoke1只验协议；10题同题与对应既有主结果做质量诊断，任何协议错误/静默fallback停止；若不是严格相同候选则不作因果归因。成功1/10前缀可复用到后续规模，每题只产生一次在线测量。
