# BG-HippoRAG2 论文实验

此目录仅保留 BG-HippoRAG2 的实验入口，不包含 HippoRAG2 Match、PropRAG、SDRAG、S2G-RAG 的运行脚本。未编号的 Python 文件是内部依赖。

| 入口 | 用途 |
| --- | --- |
| `01_build_index_cost.py` | 构建、封存方法所需索引，并记录离线构建成本；已有封存索引可跳过。 |
| `02_prepare_run.py` | 为指定数据集、冻结题序、索引及分解器配置生成运行清单。 |
| `03_run_bg_hipporag2.py` | 运行完整方法、模块消融和修复机制控制；独立样本复用此入口。 |
| `04_probe_initial_coverage.py` | 诊断原问题初始检索的候选覆盖，不生成答案。论文对应 `--topk 20`。 |
| `05_score_run.py` | 用离线 Gold 计算 EM、F1、证据召回和完整覆盖率，并导出运行开销。 |
| `06_paired_statistics.py` | 对同题序的已评分条件做配对 bootstrap，不运行任何被比较方法。 |
| `07_analyze_run.py` | 按初始证据是否完整分层，汇总证据覆盖和答题表现。 |

## 运行约定

- 在仓库根目录使用 Conda `hippo-rag` 环境，设置 `PYTHONPATH=src`。各入口可用 `--help` 查看参数。默认共享目录为 `experiment/shared`，输出目录为 `experiment/experiment_results/dense-egr`，可通过 `DEGR_SHARED` 和 `DEGR_OUTPUT` 指定。封存索引须位于当前工作树内。
- `02` 接收仅含 `id`、`question` 的有序 `--runtime` JSONL、同一批题的可写 `--cache-source` JSONL 副本，以及包含 `model.ds_llm` 的 `--common-config` YAML。不要把 Gold 放进运行输入或缓存。主实验使用 seed=42 与 DeepSeek；独立复现使用与之无交集的 seed=43 和本地 Qwen，分别用不同的清单、缓存和运行 ID。脚本不重新抽样。
- `03` 的 `--arm`：`dense-egr` 为完整版，`dense` 为 DCS-only，`egr` 为 EGR-only；`egr-no-retrieval` 禁用桥接检索（与 `egr` 配对），`no-verifier` 禁用最终校验。`original-query` 在桥接调用处用原问题替换断点种子，保留轮数和每轮段落上限；它不保证与历史归档逐题实现一致。可在清单中指定 `bridge_top_k` 和 `budget_offset` 做邻域敏感性实验，默认分别为 `3`、`2`。
- 每个进程只运行一个数据集与实验条件。沿同一固定前缀执行 `smoke-1`、`smoke-100`、`full`，按执行入口要求提供全量运行审核文件。要采集运行开销，启动时设置 `DEGR_INSTRUMENT=1`，并记录检索缓存命中情况；不能把缓存命中的调用量当成无缓存开销。
- 此目录不生成论文整表。依赖 Match 的门控对照和跨方法比较不在此运行；桥接 Top-30 的逐轮覆盖诊断也未在这些入口中独立实现。
