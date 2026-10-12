# 全量离线分析与DCD敏感性验收

来源冻结f6dd6ef；无源码策略调整。模型调用仅六variant各smoke1+10，共66次本地QA，不重检索，无外部调用。

## 完成的离线分析

- 主2x2三数据集full配对bootstrap10000/seed42、EM/FCR McNemar、F1 Wilcoxon及按比较/指标跨3数据集Holm。
- 三数据集DCD候选来源、Native-matched及补链分析。
- 三数据集Native/DCD各一对SEF误删/链破坏，MuSiQue按2/3/4hop分层。
- 六组Dense减Random配对答案分析：配置、prompt、输入题序、pool文本和索引匹配；模型服务实际revision/批次一致性未建立，不作严格因果归因。
- 2Wiki敏感性10题证据评分。

主分析：`paired-2x2-sef-v3-threshold020-full-v1/paper-analysis-full-v2/`。Random比较：`experiment/sef-budget-controls/results/unique-random-full-v1/reports/`。

## Dense减Random full答案差

| 数据集 | Native F1差 | DCD F1差 |
|---|---:|---:|
| HotpotQA | -.007546 | -.004042 |
| 2Wiki | -.000510 | +.011540 |
| MuSiQue | -.012224 | -.010860 |

六个未经多重校正的配对bootstrap95%区间均包含0。不声称相似负例训练提高答案质量，也不以p>0.05证明等效/非劣。比较时Dense有明确记录的条件恢复，历史失败完整token账本缺失；Random保留更多段落的可能影响需联合context和证据指标解释。

## 敏感性QA接线和质量

六variant全部smoke1完成、失败0，再全部smoke10完成、失败0；同一预先固定Native/Dense排序上改变窗口/配额，没有重新检索。

| Native/raw/Dense配额 | EM/F1 | Evidence Recall | FCR | 平均K |
|---|---|---:|---:|---:|
|10/10/10|.7/.7|.975|.9|12.6|
|10/20/10|.7/.7|.975|.9|14.6|
|10/30/10（参考）|.8/.8|.975|.9|15.4|
|10/50/10|.7/.7|.975|.9|15.8|
|5/30/15|.7/.7|.975|.9|16.6|
|15/30/5|.7/.7|1.0|1.0|16.5|

相对raw30参考，五种variant均在同一题a96f0a34087911ebbd67ac1f6bf848b6发生Tony Iob->Hilary Thayer Hamann，F1各下降.1；15/5虽提高证据FCR也未提高答案。已保存逐题before/after、实际候选ID/顺序、prefix1/2/5证据及QA usage，位于敏感性root/smoke10-quality-diagnosis.json。

停止决定：hold敏感性规模扩大，不自动100/full。没有确认ID映射/排序实现缺陷；不使用Gold改变窗口/配额或提示词以抹平下降。若需在更大样本正式刻画这些固定设置，须明确授权带已知下降的诊断规模，不将smoke10记为非回归通过。

## 尚待

- full预算表统一回填/部署批次与恢复口径审计。
- 效率HTTP、完整pipeline及cold/warm实验尚未启动。
- 外部基线身份仍待核验。
- 原collector含历史0.3阈值叙述，不适用本轮0.2；不能不经核对直接搬其文字到论文。
