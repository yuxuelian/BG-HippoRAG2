# 端到端 DCF-RAG 实验计划

目标：基于 `experiment/experiment_script/dcfrag`、共享索引和公共配置，安全启动端到端实验。

## 阶段
- [complete] 1. 检查脚本入口、配置、数据/索引封装和运行依赖
- [complete] 2. 完成运行前审计（Git 基线、索引封存、输入 Gold 隔离、服务状态、资源）
- [complete] 3. 执行 smoke-1 / smoke-10（用户允许索引模型与 QA 模型不一致，保留 fact-rerank fallback）
- [complete] 4. 执行 smoke-100 并完成指标审计，等待全量授权
- [pending] 5. 用户授权后执行 full 并汇报

## 运行约束
- 实验名：`dcfrag-end-to-end-2026-02-08`
- 默认 workers：`--workers=5`（实际以脚本参数为准）
- 共享索引和配置只读；输出必须隔离到实验自有结果目录
- 数据集按顺序执行，每个数据集一个共享只读索引实例
- Gold 只用于运行后评估，不进入运行时输入

## 错误记录
| 错误 | 尝试 | 处理 |
|---|---:|---|
| `conda run` 未正确使用项目 `src/hipporag`，导入旧安装版本 | 1 | 改用 `conda run -n dcf-rag env PYTHONPATH=src python`，已修复 |
| 共享索引路径与实际 `SEALED.json` 不一致 | 1 | 改为从 `SEALED.json` 读取 native manifest |
| 索引 provenance 与目标端点不一致 | 1 | 三个索引元数据端点切换到 `9999`，SEALED 哈希已更新，权限恢复 444 |
| `9999` 不提供索引 provenance 中的 `gemma-4-E4B-it-AWQ-INT4` 模型 | 1 | 用户明确允许索引模型与检索/QA 模型不一致；保留 fact-rerank fallback，继续 smoke-10 与 smoke-100 |

