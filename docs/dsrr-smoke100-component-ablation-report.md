# 修复版 DCF-RAG 组件消融报告（smoke-100）

**日期：2026-10-17；固定范围：HotpotQA、MuSiQue、2Wiki 各 canonical 前 100 题。**

本报告只使用最终的 `conditional-dcd-sef-direct-first-*-smoke100-v1` 运行产物；不以 smoke-10 估计收益。所有十个 arm、每个数据集均为 **100/100 成功、0 failed、0 duplicate**。运行时输入仅有 `id/question`、冻结初始检索段与离线分解数组；Gold answer/evidence 只在运行结束后被离线评分器读取。

## 1. 已修复的工程问题

| 问题 | 最终修复 | 验证 |
|---|---|---|
| DSRR 会覆盖直接答案、无条件增添调用 | `direct_first=True`：先执行与 DSRR-off 完全相同的直接回答；只有 `Answerable: no` 才进入分解/检索链 | `src/hipporag/qa_rescue.py`；三数据集 smoke-100 的 DSRR 直接命中率 68%–95%，仅其余题触发链 |
| DSRR JSON/行协议异常会中断 arm | 协议错误保留 trace，修复模式只执行一次预算安全的原题 fallback | 回归测试；最终 smoke-100 全 arm 完整 |
| DCD 以 Native15+Dense5 替换 Native20，造成非加性负收益 | 先保留 Native20；仅当同一上下文显式拒答，才追加冻结的 Dense 段 | 单 DCD 的 smoke-100 F1 在三个数据集均不低于 C000 |
| SEF 过滤范围过宽，HotpotQA F1 损失超过 2pp | 先用未过滤 Native 作答；只有显式拒答时才使用“前 15 Native 受保护 + SEF 尾部过滤”的工作集 | 单 SEF F1 在三个数据集均不低于 C000，且仍减少少数拒答题上下文 |
| 动态上下文使 SEF 比较不公平 | 增加 `NTX010/NTX110`：对每题按匹配 DCF arm **实际**初始 K 从 Native 排名截断，而非按均值 K | 每题 item JSON 中记录 `initial_context_ids`；控制 arm 的 K 与匹配 arm 逐题相等 |

测试：`PYTHONPATH=src pytest -q tests/test_qa_rescue.py tests/test_rescue_repair_mode.py tests/test_qa_context_merge.py tests/test_thinking_config.py tests/test_offline_decomposition.py tests/test_decomposition_audit.py`，**48 passed**。候选冻结提交：`1994a31`（条件 SEF），后续 smoke-100 审计脚本见 `audit_final_smoke100.py`。

## 2. 条件定义

| Arm | DCD | SEF | DSRR |
|---|---:|---:|---:|
| C000 | off | off | off（直接回答） |
| C001 | off | off | on（direct-first） |
| C100 | conditional Dense | off | off |
| C101 | conditional Dense | off | on |
| C010 | off | conditional SEF | off |
| C011 | off | conditional SEF | on |
| C110 | conditional Dense | conditional SEF | off |
| C111 | conditional Dense | conditional SEF | on（完整 DCF-RAG） |

“conditional” 的含义不是根据 Gold 选择题目：只由运行时、模型输出的明确 `Answerable: no` 决定是否激活。Dense、SEF 分数、Native 次序均来自运行前冻结的快照。

## 3. smoke-100 答案质量

数字为 **EM / Token-F1（%）**；括号为相对 C000 的 F1 百分点变化。

| Dataset | C000 基线 | C001：仅 DSRR | C100：仅 DCD | C010：仅 SEF | C111：完整版本 |
|---|---:|---:|---:|---:|---:|
| HotpotQA | 47.00 / 64.34 | 49.00 / 67.00 (**+2.67**) | 48.00 / 65.34 (**+1.00**) | 48.00 / 65.34 (**+1.00**) | 49.00 / 68.28 (**+3.94**) |
| MuSiQue | 14.00 / 25.29 | 17.00 / 28.29 (**+3.00**) | 15.00 / 26.44 (**+1.15**) | 16.00 / 27.44 (**+2.15**) | 16.00 / 27.79 (**+2.50**) |
| 2Wiki | 25.00 / 42.21 | 26.00 / 44.48 (**+2.27**) | 25.00 / 42.21 (**+0.00**) | 25.00 / 42.81 (**+0.60**) | 26.00 / 43.81 (**+1.60**) |

### 单组件约束结论

- **DCD：通过非劣工程门槛。** C100 相对 C000 的 F1：HotpotQA +1.00pp、MuSiQue +1.15pp、2Wiki +0.00pp；没有负收益。
- **DSRR：通过非劣工程门槛。** C001 相对 C000：+2.67pp、+3.00pp、+2.27pp；其收益来自仅对直接拒答题触发的链路，而不是重写直接可答题。
- **SEF：满足“F1 不下降超过 2pp”的约束。** C010 相对 C000：+1.00pp、+2.15pp、+0.60pp。其最终工作集平均 K（19.78、19.45、19.72）只较 20 略小，因为本版本只会在直接拒答题上过滤；这是以更强的质量保护换取更小的平均压缩量。

## 4. 加性收益与交互

采用同一 100 个 ID 的逐题 F1 差，离线 paired bootstrap（10,000 次，seed `20261017`）。95% CI 为 percentile 区间；`p_nonpositive` 是一侧 bootstrap 中差值小于等于零的比例。它是 smoke-100 的描述性稳定性证据，不替代批准后的 full 验证。

| Dataset | DSRR 主效应 | DCD 主效应 | SEF 主效应 | 完整 C111−C000 | C111−Native Top-x |
|---|---:|---:|---:|---:|---:|
| HotpotQA | +3.06pp [0.75, 6.08] | +0.64pp [0.00, 1.67] | +0.89pp [0.00, 2.06] | **+3.94pp [1.00, 7.89]**, p≤0=0.0062 | +2.17pp [0.00, 5.00], p≤0=0.0476 |
| MuSiQue | +2.13pp [0.25, 4.75] | −0.88pp [−3.00, 0.63] | +0.63pp [0.00, 1.50] | +2.50pp [0.00, 6.00], p≤0=0.0476 | +1.50pp [0.00, 4.00], p≤0=0.1307 |
| 2Wiki | +1.13pp [0.00, 2.63] | −0.33pp [−1.00, 0.00] | +0.30pp [0.00, 0.90] | +1.60pp [0.00, 4.20], p≤0=0.1271 | +1.60pp [0.00, 4.20], p≤0=0.1271 |

解释：主效应是对另两个开关四种固定状态的逐题差异取平均，因而衡量组件的平均加性贡献；完整差则是部署配置 C111 与 C000 的直接差。

- 最明确的 smoke-100 稳定正向结果是 **HotpotQA 的完整组合**：F1 +3.94pp，bootstrap 95% CI 完全为正，单侧 bootstrap p≤0=0.0062。
- MuSiQue 完整组合为 +2.50pp，方向为正，但 95% CI 下界为 0，故只能称**边界性/描述性正向**，不应声称统计显著。
- 2Wiki 完整组合 +1.60pp，亦为正向但不具有 smoke-100 统计显著性。
- DCD 在 MuSiQue/2Wiki 的平均 factorial 主效应 CI 仍跨零，说明当前动态门控保护了其单组件不退化，却不足以证明其独立答案收益；不能将它宣传为显著质量来源。

## 5. Native Top-x 公平对照

| Dataset | C010（SEF）F1 / 平均实际 K | NTX010 F1 / 同 K | C110（DCD+SEF）F1 / 平均实际 K | NTX110 F1 / 同 K | C111−NTX110 F1 |
|---|---:|---:|---:|---:|---:|
| HotpotQA | 65.34 / 19.78 | 65.34 / 19.78 | 66.11 / 19.82 | 66.11 / 19.82 | +2.17pp |
| MuSiQue | 27.44 / 19.45 | 27.29 / 19.45 | 25.29 / 19.79 | 26.29 / 19.72 | +1.50pp |
| 2Wiki | 42.81 / 19.72 | 43.21 / 19.72 | 42.81 / 19.85 | 42.21 / 19.82 | +1.60pp |

`NTX` 表明：HotpotQA 的上下文缩短主要没有改变 DSRR-off 答案；MuSiQue 的 C010 比等长度 Native 更高 +0.15pp；2Wiki 的 SEF-only 比等长度 Native 低 −0.40pp，但相对 C000 仍为 +0.60pp，且完整 C111 相对 NTX110 仍为 +1.60pp。所有差异均须与 CI 一起解释，不能用单一平均 K 代替逐题匹配。

## 6. 资源、机制与限制

| Dataset | C111 calls | C111 direct answered | C111 retrieval rounds | C111 fallback | C111 平均初始 K |
|---|---:|---:|---:|---:|---:|
| HotpotQA | 133 | 95 | 3 | 1 | 19.82 |
| MuSiQue | 408 | 70 | 46 | 22 | 19.79 |
| 2Wiki | 157 | 94 | 9 | 4 | 19.85 |

- 所有模型调用均为本机 loopback Qwen；本轮新增 DeepSeek 分解调用为 0，复用离线数组。
- `calls` 是逻辑 QA 调用数；不应被解释为端到端 GPU 成本或跨版本精确节省。
- smoke-100 是固定 prefix 的审计样本，未获得 full 授权；不外推为三数据集 full 结论，也不更新论文表格。
- 严格说，HotpotQA 是唯一在本次 smoke-100 中 CI 完全为正的完整组合；MuSiQue/2Wiki 的正向点估计还需 full 或新的独立固定样本确认。

## 7. 可追溯产物

- 最终 summaries：`experiment/experiment_results/ablation/ABL02-dsrr-only/conditional-dcd-sef-direct-first-<dataset>-smoke100-v1/summary-100.json`
- 逐题 outputs/traces：同目录各 arm 的 `items/`、`traces/`。
- 配对审计：`experiment/experiment_results/ablation/ABL02-dsrr-only/conditional-dcd-sef-direct-first-audit-smoke100-v1.json`
- 审计代码：`experiment/experiment_script/ablation/ABL02-dsrr-only/audit_final_smoke100.py`

**选择决定：hold（作为 smoke-100 通过的工程候选，但尚未晋升为 full/论文质量 champion）。** 原因不是存在单组件负收益（已消除），而是完整组合仅 HotpotQA 达到 CI 完全为正；其余数据集仍需用户批准后的 full 或独立验证集确认。
