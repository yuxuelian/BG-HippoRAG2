# 条件式 DCD/SEF/DSRR smoke-100 历史成果归档

- **冻结源码/文档提交：** `65592804ab21ce2a3029a2a3bdf2f047d3a0f846`
- **冻结 Git 标签：** `freeze-previous-goal-6559280`
- **归档文件：** `experiment/archives/dsrr-conditional-smoke100-freeze-6559280/prior-smoke100.tar.gz`
- **完整性：** `SHA256SUMS` 已由 `sha256sum -c` 验证；压缩包列出 8,296 个条目。
- **归档范围：** 三个 `conditional-dcd-sef-direct-first-*-smoke100-v1` 输出目录与原 paired audit JSON。原目录未被修改或删除。

## 归档状态（2026-10-18修订）：Gold数据流待审计，Top-x缺陷独立保留

归档的 smoke-100 结果保留以下可复用工程诊断：预算安全 fallback、重复 seed 有界修复、direct-first 的实现方向、逐题结果/trace 和服务资源观察。

但独立复核确认其不满足正式收益比较的两个硬前提：

1. **Gold实际使用情况待审计。** runner 加载含 `answers` 与 `official_evidence` 的完整记录；依用户新规则，加载行为本身允许，不足以证明泄漏。须追踪这些字段是否进入模型输入或影响运行决策，并核查分解生成来源，状态 `audit_pending`。旧版仅凭加载判失败的理由撤销。
2. **Native Top-x 对照不总是等长。** 部分组件初始上下文超过可用 Native20，旧 runner 静默截断；此外将 DSRR 检索扩展后的最终工作上下文与初始 Native Top-x 混作同一口径。

依据 `docs/gold-data-flow-policy.md`，此前数值保留为历史观测；不再因Gold加载一项统一宣告无效，也不自动恢复为已通过审计的正式收益。Gold数据流与分解来源待核查；Native Top-x相关比较仍受等长缺陷影响。单DSRR等比较须独立核验，不将Top-x缺陷无差别套用。后续允许完整记录加载，必须在模型/算法边界保证Gold不可见且不影响运行决策；Gold-blind投影推荐但不强制。Top-x仍须绑定明确逐题上下文口径。

## 2026-10-18 Gold实际数据流复核补充

依据 `docs/historical-dsrr-gold-flow-audit.md`：冻结runner/DSRR链、300份分解来源、1653份实际请求核查通过，未发现Gold暴露或运行决策使用。此前Gold数据流audit_pending在此范围内解除；仅加载失败理由撤销。不是索引/候选构建全流程认证；Top-x比较缺陷独立保留，不自动推广champion或全量/显著性结论。
