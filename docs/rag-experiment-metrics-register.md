# RAG实验指标登记（审稿补充）

所有路径均为独立结果目录；smoke-1仅验证接线，不能作为正式质量结论。C-review-060cba7首版资源采集缺口已登记hold，保留原产物，不覆盖。

| 时间 | 实验 | 候选 | 阶段 | requested/completed | 指标摘要绝对路径 | 状态 |
|---|---|---|---|---|---|---|
| 2026-10-22T19:28:16+08:00 | Dense-only及共享候选对照 | 060cba7 | smoke-1 | 1/1 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-supplement-20261022/C-review-060cba7/dense-rerank5/smoke-1/offline-metrics.json | 启动通过；资源采集待完善，hold |
| 2026-10-22T19:28:52+08:00 | 默认Gate校验器配对 | 060cba7 | smoke-1 | 1/1 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-supplement-20261022/C-review-060cba7/egr-verifier-pair/smoke-1/offline-metrics.json | 启动通过；Gate旁路，链未触发 |
| 2026-10-22T19:30:01+08:00 | 同首题强制接管诊断 | 060cba7 | smoke-1 | 1/1 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-supplement-20261022/C-review-060cba7-diagnostic/egr-verifier-pair/smoke-1/offline-metrics.json | chain/verifier执行；仅诊断，桥接未触发 |

| 2026-10-22T19:31:43+08:00 | Dense-only及共享候选对照 | 5274306 | smoke-1 | 1/1 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-supplement-20261022/C-review-5274306/dense-rerank5/smoke-1/offline-metrics.json | 启动/采集通过；2次新QA、1次缓存，Embedding31/Reranker6065 token |
| 2026-10-22T19:32:12+08:00 | 默认Gate校验器配对 | 5274306 | smoke-1 | 1/1 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-supplement-20261022/C-review-5274306/egr-verifier-pair/smoke-1/offline-metrics.json | 启动/采集通过；Gate旁路0新调用 |
| 2026-10-22T19:33:16+08:00 | 同首题强制接管诊断 | 5274306 | smoke-1 | 1/1 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-supplement-20261022/C-review-5274306-diagnostic/egr-verifier-pair/smoke-1/offline-metrics.json | chain/verifier通过；2次新QA，输入3885/输出217token；桥接未触发 |

时间列为指标文件完成时间（本地时区）。每项运行目录为其指标摘要父目录。后续修复版本完成后单独登记，不把旧产物重标为新版本。

## 六项闭环正式结果登记

| 2026-10-23T09:04:19+08:00 | Dense正式共享候选-hotpotqa | b765516/9aa5eb8 | smoke-100 | 100/100 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-closure-20261022/dense-control/smoke-100/offline-metrics.json | 完整/零缺失重复；前缀复制核验，Gold离线 |
| 2026-10-23T09:35:35+08:00 | Dense正式共享候选-hotpotqa | b765516/9aa5eb8 | full | 1000/1000 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-closure-20261022/dense-control/full/offline-metrics.json | 完整/零缺失重复；前缀复制核验，Gold离线 |
| 2026-10-23T08:59:19+08:00 | Verifier同链前缀-hotpotqa | 9822b29 | full | 1000/1000 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-closure-20261022/verifier-prefix-full/hotpotqa/summary.json | 完整离线配对，新增模型0 |
| 2026-10-23T09:44:22+08:00 | Dense正式共享候选-two_wiki | b765516/9aa5eb8 | smoke-100 | 100/100 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-closure-20261022/dense-control/two_wiki/smoke-100/offline-metrics.json | 完整/零缺失重复；前缀复制核验，Gold离线 |
| 2026-10-23T15:42:23+08:00 | Dense正式共享候选-two_wiki | b765516/9aa5eb8 | full | 1000/1000 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-closure-20261022/dense-control/two_wiki/full/offline-metrics.json | 完整/零缺失重复；前缀复制核验，Gold离线 |
| 2026-10-23T08:59:19+08:00 | Verifier同链前缀-two_wiki | 9822b29 | full | 1000/1000 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-closure-20261022/verifier-prefix-full/two_wiki/summary.json | 完整离线配对，新增模型0 |
| 2026-10-23T09:53:29+08:00 | Dense正式共享候选-musique | b765516/9aa5eb8 | smoke-100 | 100/100 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-closure-20261022/dense-control/musique/smoke-100/offline-metrics.json | 完整/零缺失重复；前缀复制核验，Gold离线 |
| 2026-10-23T16:34:05+08:00 | Dense正式共享候选-musique | b765516/9aa5eb8 | full | 1000/1000 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-closure-20261022/dense-control/musique/full/offline-metrics.json | 完整/零缺失重复；前缀复制核验，Gold离线 |
| 2026-10-23T08:59:20+08:00 | Verifier同链前缀-musique | 9822b29 | full | 1000/1000 | /home/kaibo/DCF-RAG/jcr-dense-only/experiment/experiment_results/dense-egr/review-closure-20261022/verifier-prefix-full/musique/summary.json | 完整离线配对，新增模型0 |
