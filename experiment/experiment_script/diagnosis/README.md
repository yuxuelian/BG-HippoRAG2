# DCD/SEF固定候选诊断 D01

rollback_baseline: e36d39f8e2b385bd8b5d9bbf7d0e8dd2fbd6ef28
selection: hold（诊断，不替换质量champion，不改论文）

## 预声明设计

3数据集各canonical前1→10→100；研究诊断，非直接full。full需100题审计后用户确认。每数据集单独进程，workers=5；只加载corpus文本，不加载任何索引/模型。复用冻结DCD/Native20/DCF选择，运行后才读gold评分。

所有QA固定Qwen3.5-9B-AWQ-4bit，loopback9999，temperature0/max2000/thinking两旗标false；提示和解析/受限格式恢复与现有实验一致。reranker固定loopback12002/v1，bge-reranker-v2-m3，严格检查返回完整排列，无fallback。

## 7个条件

- dcf：冻结完整系统，相同payload成功结果复用，参考不是新候选。
- protected-only：DCF protected_keys按原pool顺序，仅保护并集。
- native-matched：Native20前x_D(q)，与DCF逐题段落数完全相同，不声称token预算相同。
- pool-rerank-matched：同DCD池通用reranker Top x_D(q)，与DCF逐题段落数相同，按rerank顺序；检验简单选择+排序策略整体，不单独归因过滤。
- interleave：DCF同集合，Native与Dense分支轮流输出去重；余项按DCF顺序补齐。
- unified-rerank：DCF同集合，用统一reranker改变顺序。
- entity-link-order：DCF同集合，基于标题词与问题/段落词重叠贪心连接，只排序不插入解释。不是训练NER或真实关系路径，不声称严格实体消歧。

等数量选项选择K匹配，未执行token预算匹配。全部同集合排序条件必须集合/数量不变，FCR必须不变；覆盖@5允许变化。

## 门禁与预算

smoke1检查协议；smoke10每条件对DCF参考：F1下降>2pp或EM下降>5pp即hold并逐题审计，停止该条件100扩展；诊断下降是真实机制结果，不调参数修好看。其余条件自动100；100后等待用户full授权。参考缓存必须精确payload、问题ID、来源contract、index及生成协议匹配。
每数据集最多6个新QA条件×100=600次初次QA，最多一次受限恢复/条件；3集合计最多1800+1800；DCF参考若无法精确复用则失败，不重跑参考。rerank每题至多2次（DCD池、DCF集合）。无新SEF调用，无外部API。首次仅1/10最多180新QA，成功前缀不重跑。

所有输入payload与原始响应/失败请求持久化；网络异常不自动重试、不跟随重定向。已响应请求可解析恢复；不明确是否执行的started请求需人工核查，不重复发送。

## 使用

源脚本存本目录。复制到`experiment/experiment_results/diagnosis/D01/scripts`执行，所有输出必须在所属D01目录。运行器将源码hash、Git commit、输入/候选/来源contract/corpus/SEALED hash、服务身份与实际并发写入contract/summary。阶段输出各自summary，前缀item文件逐题复用。`--limit 1000`必须额外提供授权文件。

python <owned>/scripts/run_diagnosis.py --dataset hotpotqa --limit 10 --workers 5

结果台账位于`docs/diagnosis-experiment-ledger.md`及项目`docs/rag-experiment-metrics-register.md`；输出JSON/日志不提交Git。
