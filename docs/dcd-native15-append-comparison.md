# Native15 + Dense5 纯追加比较

- 授权：用户“进行一次实验比较”；不授权 full。
- 回滚基线：85c1934。只增独立脚本，不改正在运行的其他实验。
- 假设：Native15 原样保留、按 chunk ID 稳定去重后追加 Dense5，相对 Native15 全集合证据覆盖必不下降；答案质量不假设单调。
- 范围：HotpotQA canonical 前1题启动、前100题审计；三个 arm 串行，各10 workers；不跑 smoke10。
- Arms：Native15（匹配 H0）、Native15∪Dense5、Native20。SEF/DSRR 全关，无条件追加，无 Gold 路由，无上下文裁剪。
- 三 arm 共303次本机 QA 请求上限，无自动重试；tokenizer 请求另计。实际 Qwen3.5-9B-AWQ-4bit 服务身份预检，temperature0、thinking=false、输出2000、输入8000。
- 冻结输入：ABL02 runtime-projections-v3/hotpotqa-100.jsonl（manifest及文件哈希记录）；同 sealed index text parquet 仅读 hash_id/content，无权重/向量/图加载。不重新召回、不使用其他数据集。
- 输入排名是历史冻结 Native/Dense 候选，因此只主张 snapshot replay 效果；不报告端到端效率。与原条件式 Native20 实验不混算。
- 运行与 Gold 评价为不同命令/进程；runtime closed 后才能离线评价，证据只用于事后评分。
- 新比较键（Native15、无条件追加、固定提示词）没有已注册匹配 H0，因此本次创建唯一 Native15 baseline snapshot；后续相同键仅读复用，不重复创建。
- 结果 owner：experiment/experiment_results/dcd-native15-append-20261018-v1/；执行源码复制入 owner/scripts，并核验源码哈希。
- 指标：EM/F1、全集合ER/FCR、Recall1/2/5、coverage5/full5、实际 calls/tokens/context/耗时、逐题win/tie/loss、答案变化及请求路径。保留真实 prompt/上下文供退化审计。
- Native15 前缀保留及 ER 不下降为硬不变量；服务、协议、usage、budget错误停止，不丢题、不换题、不静默改配置。
- smoke100 后交人工审计，未经新批准不扩大 full。当前 selection=hold，尚无收益结论。

## v2 引用传输修复

- rollback=ce84501；v1 smoke1通过，smoke100 Native15收到36响应/35成功后停止，其余两arms未运行。模型将一条32位chunk hash少抄末尾c，严格校验拒绝，未评价Gold。
- v1输出保留，状态protocol_failure，不作为质量比较。v2仅将提示词引用ID映射到P1/P2短别名并严格反向映射，不模糊匹配、不更改排序、文本、样本或QA预算。所有arm一致采用新引用契约，输出独立v2，重新smoke1/100，不复用v1答案。新一轮最多303本机QA调用、无自动重试。
