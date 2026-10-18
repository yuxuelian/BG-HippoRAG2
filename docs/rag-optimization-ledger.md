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
- **选择（原始记录）：** `hold`；该选择已于 2026-10-18 被独立协议复核撤销，详见 `docs/dsrr-conditional-smoke100-archive.md`。
- **协议复核（2026-10-18修订）：** 依据 `docs/gold-data-flow-policy.md`，加载含 `answers`/`official_evidence` 的 JSON 本身不再构成失败；Gold实际暴露/使用及分解来源状态为 `audit_pending`，未证明泄漏，也未认证无泄漏。Native Top-x 在 K>20 和 DSRR扩展题上不等长/口径混用仍属独立 `protocol_failure`，限相关比较；C001−C000等单组件差值须单独审计，不能由Top-x缺陷自动否定。历史数值暂保留，不自动晋升champion或恢复显著性结论。
- **修复候选：** C-DSRR-gold-blind-runtime-projection（未运行）。它将运行时输入严格投影为 `id/question/decomposed_questions/initial_contexts`，并将 Native Top-x 比较绑定至同一逐题初始工作上下文；DSRR 后续检索扩展另行报告。
- **不提交：** 数据集、封存索引、per-item traces、JSON summaries、请求缓存、日志、`.pi/tasks` 产物。

## 2026-10-18 Gold实际数据流复核补充

依据 `docs/historical-dsrr-gold-flow-audit.md`：冻结runner/DSRR链、300份分解来源、1653份实际请求核查通过，未发现Gold暴露或运行决策使用。此前Gold数据流audit_pending在此范围内解除；仅加载失败理由撤销。不是索引/候选构建全流程认证；Top-x比较缺陷独立保留，不自动推广champion或全量/显著性结论。

## DSRR token A–D / goal8489b487

Rollback84072e6，候选A7e439ca/B7146de8/Ce82ed38/Db4857a7，全部same Hotpot prefix100、Native5、10workers、direct与judge baseline只读复用；100/100四项。A reject，B/C/D hold，原champion不变。D保平均语义省2.97%但EM-1pp，不宣称严格保质；B省11.92%但语义-.52pp/EM-2。详见docs/dsrr-token-optimization-report.md及ignored audit路径。无full、runtime产物不提交。

## JCR independent / 3294ae2
New whole-chain lines mode, Native5+iterativeNative3, n+2budget. Same100 Hotpot, direct/old results read-only reused. EM58, common96 semantic82.2917 vsdirect81.4271/legacy87.6771. Token229420 (-65.01%vslegacy), but protocol_error4/duplicate_seed7 and legacyqualityloss: hold/notpromoted, nofull. Report docs/jcr-smoke100-report.md. Oldchampion unchanged; Gold untouched.

## JCR R1/R2改进评估
R1 02c0be7 / R2 25dcb67，Hotpot100每项完整，direct/旧judge复用。共同96语义R1 83.8542/R2 85.4167 vsdirect81.4271；EM57/57，token230534/243125。R2 hold不推广，细节docs/jcr-r1-r2-comparison.md。

## JCR R3 grounded/unseenTop3
rollback28f2e78，最终71e5d2e，全部需求机制独立实现（quotes/长seed/knownmissing/+3/reintegrate统一恢复）；v5固定100，24次严格+3审计，EM52/语义70.9184vsdirect81.2959共同98/token349686，protocol22。reject不晋升，旧baseline/裁判复用，不full。schema/空白/fewshot修复与无效费用留痕见docs/jcr-r3-grounded-report.md。

## R4 span协议修复
最终aeb830a，v5固定100完整、protocol6、EM57、共同97语义80.9278vsdirect81.1031、token303015；hold不full。原文span回填331条/13次+3审计通过。报告docs/jcr-r4-repair-comparison.md。

## R5保质修复最终验收v12
freeze fd29449；固定HotpotQA100，78/78原语义满分无回退，22失败题12题提升（≥10），共同97题语义92.78%、全100题90.00%、EM64、token549821/calls236、剩余protocol_error2、Gold冲突3。满足用户88%与不回退要求；非独立泛化，3冲突未解决，full未跑。报告docs/jcr-r5-final-verification.md。

## JCR冻结重跑对比
freeze-jcr-r5-v12重跑100题与direct复用对比：EM65 vs58；语义97题93.8144 vs81.1031（+12.7113pp，CI[+5.155,+20.619]，15/80/2）；78/78保护保留，22题14提升；token4.78x。与v12原跑文本91/100一致、语义97/100一致，非逐字可复现。提示词开发集耦合未修（用户指示先不修），结论仅限开发前缀，不作full预期。报告docs/jcr-frozen-replay-comparison.md。

## JCR去题化R8
将开发集耦合提示词改写为10条题目无关模式（无题目词汇，抽象示例），并修通用省略号引用切段。R8固定100：EM67、语义97题93.8144 vs direct81.1031（+12.7113pp，CI[+5.670,+20.103]，15/80/2）、全100题92.00%、token582672、calls243、protocol_error3、78/78保护0回退、22题14提升。与耦合版语义持平且EM更高，证明无需题目特化。held-out 101-200未跑，不作full预期。报告docs/jcr-r8-decoupled-comparison.md。

## R8 heldout101–200
两组同101–200新执行，初始Native5一致100/100；直接53EM/75.5208语义 vsJCR65EM/89.5833语义共同96。差+14.0625pp CI[5.2083,22.9167]，18/74/4；token4.95倍。Gold冲突4、direct协议错1/joint0，旧100baseline未混用。运行器接线修复及语义截断/断连恢复显式留档。hold不full，见docs/jcr-heldout-101-200-report.md。
