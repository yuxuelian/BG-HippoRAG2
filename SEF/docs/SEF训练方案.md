# SEF 训练方案

## 1. 目标与基本判断

SEF（Supervised Evidence Filtering）不是生成答案的语言模型，也不是普通 reranker。它不是对候选 passage 做一次性相关性排序，而是：在 DCD 已经生成的最多 20 条候选 passage 中，识别会污染最终上下文的噪声，并在尽量保留完整证据链的前提下删除这些噪声，最后将过滤结果交给固定的生成模型。

SEF 的训练对象是孤立的 **query-context 配对文本**：它输出该 context 是否与 query 相关、是否应保留的二分类概率；在端到端推理时，再逐条应用于 DCD 的候选集合以删除低分噪声。因此它不学习候选之间的相对排序，也不训练一个输出排序列表的 reranker。

本方案采用：

- **文本编码基座：** BGE-M3；
- **训练样本：** `<question>{question}</question><context>{context}</context>`；
- **可训练模型：** BGE-M3 上的二分类头（或 LoRA 加二分类头）；
- **监督目标：** gold context 为相关，dense-retrieved non-gold context 为不相关；
- **推理输出：** 每个候选的保留概率，按阈值删除噪声。

SEF 不使用 Qwen3.5、Gemma 或其他生成式大模型作为分类基座。Qwen3.5-9B-AWQ-4bit 只负责最终答案生成，不能作为 SEF 的训练基座，否则会把“证据过滤”改变成生成式判别，增加成本和实验归因难度。

## 2. 基座模型选择

### 推荐模型

使用本机已有的：

```text
/home/kaibo/vertical-rag-finetuning-paper/ft_workspace/models/bge-m3
```

建议在 SEF 中建立一个明确的软链接或配置引用：

```text
SEF/model/bge-m3 -> /home/kaibo/vertical-rag-finetuning-paper/ft_workspace/models/bge-m3
```

BGE-M3 是当前 DCF-RAG/HippoRAG 统一配置使用的 embedding model，并且论文中的 SEF 特征已经定义为基于 BGE-M3 的 query/passage 向量。因此使用它有三个好处：

1. 与 DCD 的 dense retrieval 使用同一语义空间，训练和推理不存在编码器不一致；
2. 不需要重新训练或替换现有索引；
3. SEF 的新增参数少，能够把性能变化归因于证据过滤，而不是重新训练 embedding model。

### 不推荐的选择

- **Qwen3.5-9B / Gemma-4-E4B：** 过大，且是生成模型，不适合本任务的轻量证据分类头；
- **MiniCPM5-2B：** 可以做生成式二分类，但不符合论文当前“轻量 MLP + 冻结表示”的叙事；
- **bge-reranker-v2-m3：** 适合做 DCD 的 dense candidate reranking，但它已经作为冻结的候选重排组件使用，不应同时被改造成 SEF 的训练基座；
- **重新微调 BGE-M3：** 会改变 DCD 的 dense ranking 和原有索引，破坏候选生成与候选过滤的模块归因。

结论：**SEF 的基座模型选用 BGE-M3；实际训练采用 BGE-M3 加二分类头的 query-context 相关性判别。** 第一版可全量微调 BGE-M3，也可用 LoRA；若显存受限则冻结 BGE-M3、仅训练分类头。三者必须选定一个作为主实验协议，不能混用。

## 3. 目录约定

```text
SEF/
├── dataset/       # 预处理后的统一数据、候选池和训练样本
├── docs/          # 本方案、数据格式和运行说明
├── ft_script/     # 数据预处理、候选构造、训练和评估脚本
├── model/         # BGE-M3 路径/软链接；SEF MLP checkpoint
└── outputs/       # 日志、指标、checkpoint、阈值和预测结果
```

原始数据只读使用：

```text
/home/kaibo/ba-rag-paper/original_dataset
```

不建议直接修改原始数据，也不建议把原始数据复制到 Git 仓库。`SEF/dataset` 保存经过规范化后的中间文件和训练样本，`SEF/outputs` 保存运行结果。

## 4. 三个数据集的预处理

### 4.1 HotpotQA

原始路径为：

```text
/home/kaibo/ba-rag-paper/original_dataset/hotpot_qa
```

当前目录下是 Hugging Face Parquet 文件，建议优先使用 `fullwiki/train`，因为 DCD 的候选检索是在完整语料上进行的；`distractor` 可以作为辅助检查，但不应与 fullwiki 训练样本混用。

需要抽取并统一为：

- `question_id`
- `question`
- `answer`
- `passages`: `passage_id/title/text`
- `gold_passage_ids`

HotpotQA 的 supporting facts 原本可能是 sentence-level 标注。训练时统一映射到所属 passage ID，同一 passage 只产生一个正标签。

### 4.2 2WikiMultiHopQA

原始路径为：

```text
/home/kaibo/ba-rag-paper/original_dataset/2wikimultihopqa/train.json
```

该数据已经包含 `question`、`context`、`supporting_facts` 和 `evidences_id` 等字段。建议优先使用 `evidences_id`；如果字段缺失，再根据 `supporting_facts` 中的标题和句子位置映射到 passage ID。

### 4.3 MuSiQue

原始路径为：

```text
/home/kaibo/ba-rag-paper/original_dataset/musique/musique_full_v1.0_train.jsonl
```

只使用 `musique_full`，不要使用 `singlehop` 文件作为多跳训练集。每行包含：

- `id`
- `question`
- `paragraphs`
- `question_decomposition`
- `answer`
- `paragraphs[*].is_supporting`

其中 `is_supporting=true` 的 paragraph 映射为 gold passage。

### 4.4 统一格式

建议输出：

```text
SEF/dataset/normalized/hotpotqa_train.jsonl
SEF/dataset/normalized/2wikimultihopqa_train.jsonl
SEF/dataset/normalized/musique_train.jsonl
```

每行采用如下格式：

```json
{
  "dataset": "hotpotqa",
  "question_id": "...",
  "question": "...",
  "answer": "...",
  "passages": [
    {"passage_id": "...", "title": "...", "text": "..."}
  ],
  "gold_passage_ids": ["...", "..."]
}
```

## 5. 训练/开发划分与严格防泄露抽样

### 5.1 必须排除的评测题

`experiment/shared/00_1000_query` 中已经冻结了三个数据集各 1000 题，共 3000 个评测问题：

```text
experiment/shared/00_1000_query/hotpotqa.jsonl
experiment/shared/00_1000_query/two_wiki.jsonl
experiment/shared/00_1000_query/musique.jsonl
```

这些文件是主实验的固定评测输入。预处理和抽样脚本必须在抽样之前读取这三个文件，建立评测题排除集合；训练集、验证集、gold-context dense index 和 hard-negative mining 输入都不得包含这 3000 题。

防泄露不能只比较 `question_id`，必须同时比较数据集内原始题目 ID（如 `id`、`_id`、`question_id`）和规范化后的题目文本哈希。建议使用：

```python
text = unicodedata.normalize("NFKC", question)
text = " ".join(text.casefold().split())
question_key = sha256(text.encode("utf-8")).hexdigest()
```

规范化只用于去重和排除，不改变实际送入模型的问题文本。对于同一数据集，若 `question_id` 或 `question_key` 任一命中评测排除集合，均必须排除。跨数据集如果规范化题目文本相同，也建议排除，以避免题目变体造成间接泄露。

### 5.2 抽样流程

抽样脚本必须按以下顺序运行：

1. 读取三个原始训练集；
2. 读取 `experiment/shared/00_1000_query/*.jsonl`；
3. 对原始数据和评测数据生成统一的 `dataset`、`question_id`、`question_key`；
4. 在抽样前执行 ID 去重和规范化题目文本去重；
5. 从原始训练候选中删除所有与 3000 题命中的记录；
6. 再按固定种子抽取每个数据集最多 5000 题；
7. 再按 question ID 确定性划分训练集和开发集；
8. 对训练集、开发集再次执行防泄露断言；
9. 将排除统计和哈希清单写入 `SEF/dataset/sampling_report.json`。

**严禁先抽取 5000 题、再删除评测题后不补抽。** 正确做法是先过滤，再从剩余池中抽取 5000 题。如果过滤后不足 5000 题，脚本不得重复采样补齐，应保留实际数量并在报告中明确记录。

### 5.3 抽样数量

在完成评测题排除后，每个数据集最多抽取 5000 个问题，并按 question ID 做确定性划分：

- 4500 个训练问题；
- 500 个开发问题；
- 随机种子固定为 42；
- 不使用测试问题、测试 question ID 或测试 gold evidence 做任何训练和调参。

### 5.4 必须保存的审计结果

`sampling_report.json` 至少包含 holdout 根目录、三个数据集的评测题数量、按 ID 和 `question_key` 排除的数量、抽样/训练/开发数量、随机种子，以及 `overlap_assertion: passed`。同时保存训练、开发、评测三套 `question_id` 和 `question_key` 的数量或可重建 manifest，供后续候选生成、特征构造和训练再次验证输入边界。

建议将三个数据集的 query-context pair 合并训练一个共享 SEF 二分类模型，而不是训练三个完全独立的模型。每个 epoch 对三个数据集做均衡采样，避免样本规模较大的数据集主导模型；`dataset` 字段只用于均衡统计和分别报告，默认不作为模型输入。

阈值 `tau` 可以按数据集在验证集分别选择；并额外保留“每数据集独立训练”作为敏感性实验。

## 7. 正负样本构造：query-context 噪声相关性分类

SEF 的训练样本是**一条 query 与一条 context 的配对文本**，不是 DCD 候选集合，也不是 reranker 的排序对。模型学习的问题是：

> 当前 query 与这条 context 是否相关、是否可以作为该问题的有效证据？

### 7.1 正样本

每条原始数据都有一个或多个 `gold_context`。假设某个问题的 gold context 为：

```text
gold_context = [g0, g1, g2]
```

则构造三条正样本：

```text
<question>query</question><context>g0</context>, label=1
<question>query</question><context>g1</context>, label=1
<question>query</question><context>g2</context>, label=1
```

形式化表示为：

```text
positive(q, g_i) = (q + "\\n" + g_i, 1)
```

每个 gold context 都单独与 query 配对。这里的标签 1 表示该 context 与 query 相关，并且属于该问题给出的 gold evidence；不要求模型一次输入多个 gold context，也不要求模型学习候选之间的排序关系。

如果多个 gold context 的文本完全相同，只保留一条去重后的正样本，但必须保留原始 gold context 数量和去重数量的统计。

### 7.2 全局 gold-context 池和 Dense Index

为了构造“语义相似但实际不相关”的噪声负样本，先从三个数据集的训练数据中收集全部 gold context，建立一个约 10 万条规模的全局 context 池：

```text
P_gold = {
  (dataset, question_id, gold_context_id, gold_context_text)
}
```

只允许使用已经通过防泄露抽样的训练问题构造该池。验证问题的 gold context 和固定评测集的 gold context 都不能进入训练 Dense Index。

使用与 DCF-RAG 一致的本地 BGE-M3 对 `gold_context_text` 编码，建立 Dense Index：

```text
SEF/dataset/dense_index/gold_contexts.jsonl
SEF/dataset/dense_index/bge_m3_embeddings.npy
SEF/dataset/dense_index/faiss.index
```

Index 中每条记录至少保存：

```json
{
  "context_id": "dataset/question_id/context_index",
  "dataset": "hotpotqa",
  "question_id": "...",
  "text": "...",
  "source_split": "train"
}
```

三套数据集的 context 必须合并到同一个 index，避免负样本只来自当前数据集而过于简单。构建完成后记录 index 的模型 revision、归一化方式、维度、条目数、数据清单哈希和来源 split。

### 7.3 负样本

对每个正样本 `(q, g_i, 1)`，使用 BGE-M3 对 query `q` 在全局 gold-context Dense Index 中召回 Top-6 或更大的候选窗口。然后执行排除：

1. 删除当前 query 已经使用过的全部 gold context，不能只删除当前的 `g_i`；
2. 删除文本完全相同或规范化文本相同的 context；
3. 删除来自固定评测题、验证集或其他禁止 split 的 context；
4. 从剩余候选中选择一个语义相似但不属于当前 query gold evidence 的 context。

例如：

```text
当前 query 有 3 条 gold context：g0, g1, g2
正样本：q+g0、q+g1、q+g2，共 3 条
Dense Top-6 中排除 g0、g1、g2 后，选择 n0、n1、n2
负样本：q+n0、q+n1、q+n2，共 3 条
```

最终该 query 形成 6 条训练数据：

```text
(q + "\\n" + g0, 1)
(q + "\\n" + g1, 1)
(q + "\\n" + g2, 1)
(q + "\\n" + n0, 0)
(q + "\\n" + n1, 0)
(q + "\\n" + n2, 0)
```

因此，对于一个 query，负样本数量严格等于去重后的正样本数量：

```text
num_negative(q) = num_positive(q)
```

如果某个 query 有 2 条 gold context，就构造 2 条正样本和 2 条负样本；如果有 4 条 gold context，就构造 4 条正样本和 4 条负样本。若 Top-6 排除后不足以提供足够的未使用相似负例，应扩大召回窗口，例如 Top-20、Top-50，而不是使用当前 query 的 gold context 充当负样本。

每条负样本为：

```text
negative(q, n_j) = (q + "\\n" + n_j, 0)
```

这里的负 context 不是“随机无关文本”，而是从全局 gold-context 池中召回的高相似、但对当前 query 不构成支持证据的 context。该设计用于模拟 SEF 推理阶段需要删除的困难噪声。

### 7.4 三个数据集的样本均衡

三个数据集分别统计正负配对后的样本数。目标是每个数据集构造不少于 20,000 条配对数据，且三个数据集在最终训练数据中的规模尽量均衡：

```text
hotpotqa:       >= 20,000 pairs
2wikimultihopqa: >= 20,000 pairs
musique:        >= 20,000 pairs
```

这里的“20,000 条”指最终的 query-context 样本条数，包含正样本和负样本；因此至少对应约 10,000 个正样本和 10,000 个负样本。实际抽样不必机械补足 20,000；如果经过去重、泄露排除或负样本不足后数量低于目标，应保留真实数量并在报告中说明。

训练脚本应采用均衡抽样，避免样本最多的数据集主导模型。可采用每个 epoch 按相同数量抽取三个数据集，或先把三个数据集裁剪到相同的 pair 数量再合并。

## 8. 数据划分与防泄露

抽样顺序必须是：

1. 先排除 `experiment/shared/00_1000_query` 中三个数据集共 3000 个固定评测问题；
2. 再按问题 ID 和规范化问题文本哈希去重；
3. 再从剩余问题中抽取训练问题；
4. 按 query 级别做 9:1 训练/验证划分；
5. 只使用训练问题的 gold context 构建 Dense Index；
6. 用训练 Dense Index 生成训练负样本；
7. 用验证问题的 gold context 构建验证正样本，但验证 gold context 不进入训练 Dense Index；
8. 对训练、验证和固定评测集做三方 overlap assertion。

不能按 query-context 样本随机切分 9:1，否则同一个 query 的正样本可能进入训练集、负样本或验证集，造成泄露。正确做法是先按 query 划分，再展开成正负 pair。

每个 query 的所有 gold context、所有对应负 context 和全部配对样本必须属于同一个 split。验证集只用于选择 checkpoint、阈值和报告验证性能，不参与训练 index、负样本 mining 或参数更新。

## 9. SEF 模型输入与训练配置

每条模型输入明确为：

```text
<question>{question}</question><context>{context}</context>
```

输出为二分类 logits：

```text
logit = SEF(query, context)
probability = sigmoid(logit)
```

推荐使用本地 BGE-M3 作为文本编码基座，并在其上增加一个二分类头：

```text
BERT encoder(<question>{question}</question><context>{context}</context>)
        ↓
attention/mean pooling
        ↓
Linear(hidden_size, 1)
        ↓
logit
```

这不是把 `bge-reranker-v2-m3` 当作 SEF 基座，也不是训练一个输出排序列表的 reranker。BGE-M3 只是用于表示 query-context 配对文本，训练目标是噪声过滤相关性分类。

推荐第一版配置：

```text
loss: BCEWithLogitsLoss
optimizer: AdamW
learning_rate: 2e-5  # BGE-M3 全量微调时使用；仅训练分类头时可使用 2e-4
weight_decay: 0.01
max_length: 512 或 768
batch_size: 按显存设置，建议 8-32
epochs: 3-5
split: query-level 9:1
seeds: 42, 43, 44
```

如果显存不足，优先采用 LoRA 或冻结 BGE-M3、只训练 pooling 后的分类头；但主实验必须固定一种方案，并报告 BGE-M3 是否更新。不能一部分实验更新 BGE-M3、另一部分实验冻结而不区分。

验证阶段报告：

- pair-level Precision、Recall、F1、AUROC；
- 正样本保留率；
- 噪声删除率；
- gold evidence 的过滤召回率；
- 过滤后平均 context 数量和 token 数；
- 端到端 Evidence Recall、FCR、EM/F1。

分类指标只能证明 query-context 判别能力，不能替代最终的噪声过滤和端到端指标。

## 10. 阈值选择与推理过滤

SEF 的阈值是二分类概率的保留阈值，不是 reranker 的 Top-K 截断参数。对于 DCD 产生的每个候选 passage，SEF 输入 `<question>{question}</question><context>{context}</context>`，输出相关概率；分数低于阈值的候选作为噪声删除。阈值必须在验证集选择，不能依据固定 3000 题评测集选择。

不能只写“在开发集上选择阈值”，必须保存可复现的选择规则。推荐流程：

1. 在开发集上扫描 `tau ∈ {0.05, 0.10, ..., 0.95}`；
2. 对每个阈值计算：
   - Evidence Recall；
   - FCR；
   - 答案 EM/F1；
   - 平均保留证据数 Avg.K；
   - Context Tokens；
3. 先排除违反上下文长度上限的阈值；
4. 在剩余阈值中选择 FCR 与答案 F1 的综合最优值；
5. 若存在并列，选择 Avg.K 较小的阈值；
6. 每个数据集单独保存 `tau`。

推荐先用如下明确的选择目标作为默认实现：

```text
utility = 0.5 * normalized_FCR + 0.5 * normalized_answer_F1
```

同时设置平均上下文长度约束。最终论文应报告具体权重、长度上限和并列处理规则，而不是只描述“综合表现”。

如果阈值过滤后为空，回退到 SEF 分数最高的 1 条候选；该回退规则不能在测试集上重新调节。

## 11. 脚本设计

已实现的数据构建脚本位于 `SEF/ft_script`：

```text
sef_data_common.py
01_build_gold_context_milvus_index.py
02_build_sef_pair_datasets.py
bge_m3_config.yaml
```

两个数据构建脚本都只读取 `bge_m3_config.yaml` 中定义的既有BGE-M3 HTTP embedding服务；它们不在进程内加载模型权重。默认运行顺序为：

```bash
# 先完成：固定3000题排除、query级9:1划分、训练gold context收集，
# 并建立 SEF/dataset/versions/v1/gold_context_index/gold_contexts.db。
python SEF/ft_script/01_build_gold_context_milvus_index.py \
  --raw-root /home/kaibo/ba-rag-paper/original_dataset \
  --holdout-root experiment/shared/00_1000_query \
  --output-root SEF/dataset \
  --version v1 \
  --bge-config SEF/ft_script/bge_m3_config.yaml \
  --target-index-contexts 100000

# 从上述 Milvus Lite index 召回相似非gold context，构造版本化训练/验证 pair。
python SEF/ft_script/02_build_sef_pair_datasets.py \
  --dataset-root SEF/dataset \
  --version v1 \
  --bge-config SEF/ft_script/bge_m3_config.yaml \
  --initial-top-k 6 --fallback-top-k 50 \
  --pairs-per-dataset-total 20000
```

输出包括：

```text
SEF/dataset/versions/v1/gold_context_index/gold_contexts.db
SEF/dataset/versions/v1/gold_context_index/gold_contexts.jsonl
SEF/dataset/versions/v1/gold_context_index/manifest.json
SEF/dataset/versions/v1/splits/train_queries.jsonl
SEF/dataset/versions/v1/splits/validation_queries.jsonl
SEF/dataset/versions/v1/pairs/train.jsonl
SEF/dataset/versions/v1/pairs/validation.jsonl
SEF/dataset/versions/v1/pairs/manifest.json
```

`gold_contexts.db`、JSONL训练数据和运行产生的manifest均为数据产物，不应加入Git。DCD/HippoRAG只在后续端到端验证中提供待过滤候选，不能替代这里的gold-context dense negative mining。

## 12. 输出文件

每个随机种子单独保存：

```text
SEF/outputs/seed42/checkpoint.pt
SEF/outputs/seed42/config.json
SEF/outputs/seed42/train_metrics.jsonl
SEF/outputs/seed42/dev_metrics.jsonl
SEF/outputs/seed42/candidate_diagnostics.json
```

阈值和最终汇总保存为：

```text
SEF/outputs/thresholds.json
SEF/outputs/summary_mean_std.json
SEF/outputs/predictions_dev.jsonl
SEF/outputs/candidate_miss.jsonl
SEF/outputs/filter_errors.jsonl
```

`thresholds.json` 至少保存：

```json
{
  "hotpotqa": {"tau": 0.42, "selection_rule": "..."},
  "2wikimultihopqa": {"tau": 0.38, "selection_rule": "..."},
  "musique": {"tau": 0.45, "selection_rule": "..."}
}
```

示例数值仅用于说明格式，不能提前写入真实结果。

## 13. 必须进行的验证

训练完成后先做小规模检查，不直接启动完整实验：

1. 逐条检查每个正样本的 context 确实属于该 query 的 gold context；
2. 检查每个 query 的正负数严格相等，`num_negative(q)=num_positive(q)`；
3. 检查负 context 不属于该 query 的任一 gold context，且规范化文本不重复；
4. 检查训练/验证/固定 3000 题的 question ID 与 question hash 三方无交集；
5. 检查训练 Dense Index 只由训练 split 的 gold context 构建，且记录接近 10 万条的实际条目数；
6. 检查 Top-6 不足时会扩大检索窗口，而不是产生随机负样本或漏配；
7. 检查三个数据集最终 pair 数量与正负比例，并验证均衡采样；
8. 检查至少一个 batch 可以完成前向、反向和保存 checkpoint；
9. 检查验证集不参与训练 index、负样本挖掘、参数更新或阈值以外的训练流程；
10. 对固定 3000 题进行端到端过滤前，再次验证其 question ID/hash 未写入任何训练 pair、index manifest 或 checkpoint 选择记录。

正式训练至少报告：

- 分类 Precision、Recall、F1、AUROC；
- Evidence Recall；
- FCR；
- Avg.K；
- Context Tokens；
- 最终生成 EM/F1；
- 三个随机种子的均值和标准差。

分类指标不能替代证据指标，也不能直接证明生成答案质量提升。

## 14. 最终推荐方案

最终采用以下主方案。SEF 是**query-context 噪声相关性二分类器**，不是 reranker：

```text
基座：BGE-M3 + 二分类头（全量微调或 LoRA/冻结编码器二选一，并固定方案）
正样本：`<question>{question}</question><context>{gold_context}</context>`，标签 1
负样本：BGE-M3 从三数据集训练 gold-context 池中召回的相似但非 gold context，标签 0
配比：每个 query 的负样本数 = 其去重后 gold_context 数
全局 index：三数据集训练 split 的 gold context 合并，目标约 100,000 条
数据规模：三个数据集分别尽量构造 >=20,000 条 pair，并均衡采样
划分：先按 query 做 9:1 训练/验证划分，再展开 pair，绝不按 pair 随机切分
泄露控制：先排除固定评测 3000 题；ID 和规范化问题文本 hash 均不得重叠
损失：BCEWithLogitsLoss
优化：AdamW；全量微调 lr=2e-5，分类头-only lr=2e-4
阈值：仅在验证集选择；固定 3000 题绝不参与训练、index 构建、hard-negative mining 或选择
生成器：保持 Qwen3.5-9B-AWQ-4bit 不变
```

DCD 负责在端到端推理中产生待过滤候选，SEF 对每个候选的 `<question>{question}</question><context>{context}</context>` 预测相关概率并删除低分噪声，生成器保持固定。这样可将“相似但无效的 context 过滤能力”与 DCD 候选覆盖、最终答案生成明确区分。
