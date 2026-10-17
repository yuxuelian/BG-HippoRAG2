# RAG 优化候选账本

## C-DSRR-conditional-components-smoke100

- **rollback baseline:** `09a794b`
- **candidate commits:** `247663d`（DSRR direct-first）、`ae70b1e`（DCD 增量修复）、`1994a31`（条件 SEF）、`8f8f7db`（最终审计）
- **质量 champion:** 当前 smoke-100 工程候选；尚未批准 full，不更新论文/正式 champion。
- **假设：** (1) DSRR 只在直接回答明确拒答后启动，避免重写可答题；(2) DCD/SEF 只在直接拒答后改变工作上下文，可避免可答题的噪声/候选替换退化。
- **固定条件：** 三数据集固定 canonical 前 100 ID；Qwen 本机 loopback、非 thinking；离线预先分解数组；封存索引；Gold 仅运行后评估；每数据集一个只读索引实例、`workers=5`。
- **比较与输出：** `conditional-dcd-sef-direct-first-{hotpotqa,musique,two_wiki}-smoke100-v1`（忽略的运行产物）；离线配对审计 `conditional-dcd-sef-direct-first-audit-smoke100-v1.json`。
- **Gold 隔离：** 运行时 manifests/items 明记 `none_at_runtime`；评估脚本在运行结束后才读取 answer/evidence sidecar。
- **机制不变量：** DSRR direct-first；DCD 为明确拒答后的 Dense 增量；SEF 为明确拒答后的尾部降噪；`NTX010/NTX110` 对每题用匹配 DCF arm 的实际初始 K 截断 Native。
- **结果概要：** 完整 C111 相对 C000 的 F1：HotpotQA +3.94pp（bootstrap 95% CI +1.00..+7.89，p≤0=.0062）；MuSiQue +2.50pp（CI 0.00..+6.00）；2Wiki +1.60pp（CI 0.00..+4.20）。单 DCD、单 DSRR 在三数据集均无点估计负收益；SEF 均未超过允许的 −2pp F1 下界。
- **资源/稳定性：** 每数据集每 arm 100/100 成功，0 failed/duplicate；完整 arm 的逻辑 QA calls 分别为 133/408/157（HotpotQA/MuSiQue/2Wiki）。
- **选择：** `hold`。smoke-100 证明 HotpotQA 的完整组合稳定正向；MuSiQue/2Wiki 正向点估计但未取得同等显著性。未经 full 批准不得宣传为 full 或论文结论。
- **不提交：** 数据集、封存索引、per-item traces、JSON summaries、请求缓存、日志、`.pi/tasks` 产物。
