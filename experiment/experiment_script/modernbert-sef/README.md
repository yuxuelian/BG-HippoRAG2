# 当前论文实验脚本：ModernBERT-SEF（正负类权重1:1）

当前唯一实验入口目录。旧`dcfrag/`和`dcfrag-new-sef/`已归档，不提供兼容alias；不要根据旧README恢复旧总控。训练与数据构造入口另在`SEF/ft_script/`。模型固定step1742：Dense τ=.009、Random τ=.2；模型checkpoint来源见`configs/selected_sef_models.yaml`。QA固定Qwen3.5-9B-AWQ-4bit、temperature0、max2000、thinking两旗标false。模型权重不在worker加载。

## 入口（从01连续编号）

| 编号 | 脚本 | 用途/论文关联 |
|---|---|---|
| 01 | `01_test_threshold_sensitivity.py` | Native20 Dense/Random原始阈值单组full，表7、表5Native正式SEF结果 |
| 02 | `02_queue_test_sensitivity_full.py` | 24k原始敏感性总队列，顺序管理模型服务 |
| 03 | `03_run_sef_followup_arm.py` | 固定DCD新SEF与逐题数量控制，表2/4/5 |
| 04 | `04_queue_sef_followup_full.py` | 15k后续full总队列 |
| 05 | `05_queue_threshold_boundary.py` | 高阈值描述性边界，不改变正式τ |
| 06 | `06_run_unified_full_arm.py` | 新Native5/10/20、DCD-All、DCD参数候选QA重放、MuSiQue低阈值 |
| 07 | `07_queue_unified_full.py` | 统一口径补齐队列，无检索/索引重建 |
| 08 | `08_collect_unified_metrics.py` | 新Top5配对统计、CI、Holm及输入压缩，表8/4 |
| 09 | `09_modernbert_inference_service.py` | 独立ModernBERT HTTP服务，2048、batch4、禁止静默截断 |
| 10 | `10_analyze_evidence_filtering.py` | 新item schema的候选覆盖/过滤误删/链破坏离线分析 |
| 11 | `11_prepare_workspace.py` | 为新run复制当前编号脚本和配置；禁止覆盖既有run |

不编号的3个文件是必要import库：`runner_support.py`、`qa_answer_protocol.py`、`sensitivity_format_recovery.py`。公共选择工具`sef_selection.py`由01/03/06导入。`configs/selected_sef_models.yaml`中的`sef_selection.native_keep_top_k`、`dense_keep_top_k`默认各5，分别保护Native与重排Dense分支前缀，不参与SEF评分；设置0关闭对应保护。具体语义和未评估边界见`docs/SEF_PREFIX_PROTECTION.md`。

## 创建新工作区与恢复规则

先执行11，复制后再运行所属workspace的脚本。数据集必须串行，共享只读数据/索引。已有run必须用原冻结脚本恢复，不复制新编号脚本覆盖原run，否则script hash变化会拒绝恢复。不要为了新编号重新运行成功实验。

```bash
python experiment/experiment_script/modernbert-sef/11_prepare_workspace.py --run-id <new-run-id>
```

当前正在运行的`experiment/experiment_results/unified-qa-full-01/scripts/49_queue_unified_full.py`保留原冻结编号，不修改；运行中的48/49/50与新06/07/08分别对应。新编号仅用于以后创建的workspace。

## 归档分类

- 旧BERT端到端实验和服务、旧硬编码.2总控：归档，不再调用。
- 旧时延/吞吐、排序/兜底消融、旧smoke/dev/index构建：用户取消或本论文没有对应新实验需求，归档。
- 旧重复评分/汇总和只支持旧results schema的分析：归档；新summary已有离线评分，08/10使用新item结果。
- 纯DCD旧运行器归档，但DCD研究条件没有被删除：当前06读取冻结候选并以统一QA协议重放参数实验；不读旧答案作新结果。
- 历史授权、协议和实验台账保留于`docs/`，其历史命令不作为当前入口。路径映射见`script-path-mapping.json`；操作记录见`SCRIPT_CLEANUP.md`。

## 尚未完整自动化的部分

10可分析新逐题pool/keys，但没有自动完成MuSiQue hop分层、输入长度分层或Native/Dense分支来源重构；这些后续需按新schema增加离线分析，不应恢复旧BERT脚本。08只处理主表配对统计与DCD压缩，不等于已经导出所有论文表格。正文/论文文件本轮未改。
