# 论文实验抽样与官方证据准备

从 `/home/kaibo/original_dataset` 的 MuSiQue answerable dev、2Wiki dev、HotpotQA distractor validation 各无放回随机抽样 2000 题。种子 42，随机数生成器按 musique → two_wiki → hotpotqa 顺序共享，与原抽样脚本一致。

```bash
python dataset_paper/sample_script/sample_datasets.py --input-dir /home/kaibo/original_dataset --sample-size 2000 --seed 42
python dataset_paper/sample_script/split_sampled_datasets.py
python dataset_paper/sample_script/extract_official_gold_evidence.py
python dataset_paper/sample_script/validate_sample_results.py
```

输出 `dataset_paper/sample_results/{hotpotqa,musique,two_wiki}.jsonl`，各 2000 题。每个文件保持抽样顺序，前 1000 题进入 `experiment_dataset`，后 1000 题进入 `experiment2_dataset`；不二次打乱、不创建 experiment3_dataset。

每个子目录含三个题目文件以及三个同名 `*.official_gold_evidence.jsonl`。证据文件与题目文件的 ID、数量和顺序完全一致，字段结构参考 `experiment/shared/00_1000_query/*.official_gold_evidence.jsonl`：

- MuSiQue：使用 `paragraphs[].is_supporting`，保留 `question_decomposition` 官方证据链。
- HotpotQA/2Wiki：使用 `supporting_facts` 标注定位上下文及句子；2Wiki 保留 `evidences` 链。
- 缺少、歧义或越界的官方证据会直接报错，绝不使用答案字符串匹配或模型推测。

`split_report.json` 和 `validation_report.json` 记录顺序、来源、数量和 SHA-256。校验还对三个历史证据文件逐条进行格式/内容回归；历史文件与当前原始数据不一致的记录单独列入 `historical_differences`，不据此修改本次数据。新生成文件的来源映射、数量和顺序检查仍为严格断言。

本任务不调用模型、不构建索引、不运行 QA。题目文件保留原抽样结构（包含 answers），运行推理时应仅投影允许的运行字段；官方证据 sidecar 仅限离线评估，不得用于检索、重排、生成或建立 Gold-selected 语料。

可选语料文本导出（本次未执行）：

```bash
python dataset_paper/sample_script/extract_context_corpus.py
```

注意：这只是抽样题上下文导出，不是完整数据 split 的索引语料，也不是去重语料。源数据、抽样结果、Gold sidecar 和报告属于生成产物，不提交 Git。
