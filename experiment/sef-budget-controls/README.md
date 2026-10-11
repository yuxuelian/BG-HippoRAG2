# SEF 同预算截断对照（独立实验）

## 隔离边界

本目录只新增脚本，不修改任何现有 runner、modules.yaml 或实验结果。上游 Native20/DCD-All/SEF 快照仅只读。输出强制位于本目录 `results/`；禁止与上游路径重叠。没有本地模型加载、检索、重排、Gold runtime 输入或源结果 write-back。只读取 sealed index 的 hash_id/content 文本列，不加载向量或索引实例。

所有入口默认计划模式；`run.py --execute` 才生成 QA。`score.py` 离线读取 Gold；`summarize.py` 不调用模型。不提供自动越过 smoke gate 的 full 队列。

## 对照定义

| family | mode | 实际输入 |
|---|---|---|
| native | top5 / top10 | 纯原生 HippoRAG 排名前5/10条 |
| native | matched | 该题 Native+SEF 实际保留 x_i 条，取原生排名前 x_i 条 |
| native | sef | 同期 QA replay：复用 Native+SEF 实际选择的段落 |
| native | all | 同期 QA replay：原生候选池完整输入（现有数据20条） |
| dcd | matched | 该题 DCD+SEF 保留 x_i 条，取 DCD 合并顺序前 x_i 条 |
| dcd | sef / all | 同期 DCD+SEF / DCD-All QA replay |

DCD 的前缀不是“纯 Native”。逐题 matched 使用 SEF 数量作为预算 oracle，是诊断对照，不是无需 SEF 的独立可部署基线。空集沿用上游最高概率一条 fallback 的实际数量，不另改语义。脚本核验 labels/order/fallback/final selection 一致性。

固定Top5/10不读取SEF也可运行。没有按测试集均值选择Top9。相同条数不等于相同token，汇总保留实际prompt/completion token和context字符统计。现有Top20只是过滤前参考，不作为证明分类删除优于截断的唯一证据。

## 执行示例（默认只计划）

从仓库根执行。`PY` 使用含requests/yaml/pyarrow的环境；评分还需要HippoRAG依赖，建议dcf-rag环境。

```bash
PY=/home/kaibo/miniconda3/envs/dcf-rag/bin/python
S=experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-v1
O=experiment/sef-budget-controls/results/v1
CFG=$S/configs/common.yaml

# 固定预算原生Top5；Top10只需替换mode和output
$PY experiment/sef-budget-controls/run.py --dataset hotpotqa --family native \
  --mode top5 --source-dir "$S/smoke-100/native20/hotpotqa" \
  --config "$CFG" --limit 1 --workers 5 --output "$O/smoke-1/native-top5/hotpotqa"

# 同数量截断与同期SEF；分别运行matched和sef，保持相同源/参考/config
for MODE in matched sef; do
  $PY experiment/sef-budget-controls/run.py --dataset hotpotqa --family native \
    --mode "$MODE" --source-dir "$S/smoke-100/native20/hotpotqa" \
    --sef-dir "$S/smoke-100/native20-sef/hotpotqa" --config "$CFG" \
    --limit 1 --workers 5 --output "$O/smoke-1/native-$MODE/hotpotqa"
done
# 确认计划后添加--execute；先1，再10，质量/协议审计后100。
# smoke100通过并明确批准后才执行1000。当前只批准开发脚本，不默认运行。

$PY experiment/sef-budget-controls/score.py --dataset hotpotqa \
  --run-dir "$O/smoke-1/native-matched/hotpotqa"
$PY experiment/sef-budget-controls/score.py --dataset hotpotqa \
  --run-dir "$O/smoke-1/native-sef/hotpotqa"
$PY experiment/sef-budget-controls/summarize.py \
  --before "$O/smoke-1/native-matched/hotpotqa" \
  --after "$O/smoke-1/native-sef/hotpotqa" \
  --output "$O/reports/hotpotqa-smoke1-matched-vs-sef.json"
```

2Wiki/MuSiQue替换dataset和源目录。DCD matched/SEF改family=dcd、source=dcd-all、sef-dir=dcd-sef。固定预算vsSEF也用summarize比较。

## 恢复与身份

每题立即原子写入 `results/<id>.json`；失败单独记录，没有自动重复请求。同一命令重启只调用缺失题，成功题须匹配fingerprint/id/status。生成配置、系统prompt、解析器/runner源码、全池文本、候选顺序、选中顺序、上游参考配置都进入identity。workers不改变结果身份；不按cursor跳过。不同limit使用独立gate目录，不覆盖旧gate。上游full尚未完成也只能读取该limit前缀全部成功的题，不跳过缺失题。

执行前检查本地 `/models` 模型名并强制双thinking=false；拒绝非loopback端点和HTTP重定向。模型名不能证明权重revision固定，身份文件对此明确标注；必须另外固定服务部署才能作严格因果结论。每次请求原始响应和usage保存在该题结果。失败响应/超时可能缺usage，不得把成功项token合计写成所有尝试总费用。

## 评分与结论边界

score仅允许本目录已闭合、canonical ID完整且fingerprint一致的输出。底层复用既有离线EM/Token-F1、Recall@1/2/5、evidence coverage/FCR、token/context、协议指标计算，不改源runner或上游快照。结果保存于本实验。

summarize检查同dataset/family、候选池、题目顺序、配置、prompt、全池文本，matched-vs-sef额外检查逐题等数量和同SEF参考；保存完整评分向量及10000次seed42配对bootstrap和EM discordant test。区间未做多重校正，不声称显著性/非劣性。成本仅QA replay，未包含上游retrieval/SEF，不能推出端到端加速。

关键结论应由 matched-vs-sef 决定：如果原生截断同样好或更好，就未证明SEF分类选取的额外收益；不可为了突出SEF而选择有利K。

## 已完成验证

5项无模型单元测试通过；三数据集x两候选来源的真实前10题matched dry-plan通过（0模型调用）。首次dry-plan发现sealed runtime另有contexts字段，已修复为只允许既有schema、显式投影id/question并忽略contexts。生成/恢复/离线评分尚未做真实模型接线验收，不把dry-plan称为实验完成。
