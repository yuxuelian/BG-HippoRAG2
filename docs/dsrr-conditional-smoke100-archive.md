# 条件式 DCD/SEF/DSRR smoke-100 历史成果归档

- **冻结源码/文档提交：** `65592804ab21ce2a3029a2a3bdf2f047d3a0f846`
- **冻结 Git 标签：** `freeze-previous-goal-6559280`
- **归档文件：** `experiment/archives/dsrr-conditional-smoke100-freeze-6559280/prior-smoke100.tar.gz`
- **完整性：** `SHA256SUMS` 已由 `sha256sum -c` 验证；压缩包列出 8,296 个条目。
- **归档范围：** 三个 `conditional-dcd-sef-direct-first-*-smoke100-v1` 输出目录与原 paired audit JSON。原目录未被修改或删除。

## 归档状态：保留诊断证据，禁止作为有效收益结论

归档的 smoke-100 结果保留以下可复用工程诊断：预算安全 fallback、重复 seed 有界修复、direct-first 的实现方向、逐题结果/trace 和服务资源观察。

但独立复核确认其不满足正式收益比较的两个硬前提：

1. **运行时 Gold 隔离无效。** runner 对每题直接 `json.load` enriched decomposition 文件；这些文件含 `answers` 与 `official_evidence`。即便后续代码仅取 `decomposed_questions`，运行时已经加载了禁止字段。
2. **Native Top-x 对照不总是等长。** 部分组件初始上下文超过可用 Native20，旧 runner 静默截断；此外将 DSRR 检索扩展后的最终工作上下文与初始 Native Top-x 混作同一口径。

因此此前 `docs/dsrr-smoke100-component-ablation-report.md` 中的数值现被分类为**历史、协议无效的诊断观测**，不得作为稳定显著性、质量 champion、论文或 full 决策依据。后续候选必须通过 Gold-blind runtime projection，并把 Native Top-x 限定到同一逐题初始生成工作上下文或明确分离其与 DSRR 后续检索扩展。
