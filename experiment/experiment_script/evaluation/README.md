# 公共离线评估器

semantic_evaluate.py：EM不变、EM1语义直接1、EM0模型裁判、初始/最终Gold Context Recall，不报告Token-F1。

```bash
PYTHONPATH=src python experiment/experiment_script/evaluation/semantic_evaluate.py \
 --run experiment/experiment_results/<run>/smoke-100 \
 --dataset hotpotqa --arms C000 C001 FORCED --workers 3
```

默认dry-run。实际执行加 --execute --approved-new-calls N（外部>20须明确审批）。默认workers3；每题完成立即原子写items/<id>.json，不等一批完成才写。请求响应同样逐题保存。成功评分按源文件/提示词/模型哈希匹配恢复；重启扫描全部输入，跳过成功文件；已有完整响应但未生成评分时本地解析，不重发；started无响应属于不确定调用，停止等待人工处理，不自动重试浪费token。每次最多workers个提交，单题失败仍保存其他已完成题。写锁防止两个公共运行器同时写同目录。不要与旧不带锁的评分进程重叠运行。

结果继续使用semantic-metrics-v2，保持旧合同缓存兼容，不因worker变化重复裁判。--dataset支持hotpotqa/musique/two_wiki；输入必须是本项目items schema（status/query_id/question/answer/initial_context_ids/context_ids），不是任意JSON通用适配。裁判cost与RAG分开，Gold冲突不悄悄纳入正式语义均值。

后续复用使用此公共入口，旧ablation脚本仅作冻结历史版本，勿用于新实验。
