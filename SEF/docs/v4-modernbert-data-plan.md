# ModernBERT v4数据构造

用户授权重新构造数据，完整输入token过滤由BERT512改ModernBERT2048。baseline3dd0f0699e45f2265cdb03cc1dfdec327cf07ba9。仅构造数据，不训练、不改论文、不覆盖v1/v2/v3。

- 使用SEF/model/ModernBERT-base/tokenizer.json，XML问题/上下文+CLS/SEP，关闭截断/padding；任一gold正例超2048跳过整个query，负例超限跳过候选，不裁切文本。
- 继承v2训练/验证问题成员，按原始官方train恢复完整gold（MuSiQue仅answerable，gold数等hop），排除测试3000题ID/hash/问题答案泄漏。
- 每集20000pair，正负各10000；train54000/dev6000；每问题所有gold均成正例，各匹配相同数量弱负例。
- MuSiQue train2/3/4hop各6000pair，dev664/672/664；保留整问题，不切gold分组。
- 负例仍来自训练gold-context索引，用BGE相似挖掘，排除当前gold/同题同标题/答案实体/近重复。候选池存在长文本，不把512训练pair直接换tokenizer后称新长数据。
- 原Milvus数据库不直接打开，v4/mining-index下复制后搜索，前后验证原DB hash。单索引、数据集顺序，原输入只读。
- 每query独立原子success JSON恢复，journal和pair JSONL为派生结果。
- smoke每split160pair先构造/审计，通过后full；全量需60000pair且所有断言/长度/隔离审计通过才标可训练。

调用：仅127.0.0.1:12001/v1 BGE embeddings，最多构造源候选问题约6万条、批64；无需外部LLM/裁判，无QA请求，不加载模型权重。计数记录在输出manifest/日志。索引是既有train-only封存来源，不构造测试索引。

脚本13_build_modernbert_v4.py、14_audit_modernbert_v4.py。注意tokenizer与长度改变会改变可选query/负例，train/dev边界不变但最终选中问题可以不同；比较模型时不能将数据改变全部归因模型本身。
