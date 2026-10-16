# SQ02-native20同计划逐步问答对照

rollback2cbc562，source freeze d0cf028；源experiment/experiment_script/diagnosis/SQ02-native20，输出同experiment_results。当前SQ01-r1保留对照，无旧排序候选依赖。
变化仅context source由DCF最终过滤池换Native/PPR Top20，无DCD/Dense rerank/保护/SEF。原20段每步全部输入，固定顺序；模型QA9999/Qwen3.5-9B-AWQ-4bit/temp0/thinking双false和plan/step提示预算沿SQ01-r1。每题原question-only plan精确payload复用，300/300计划复用、无新plan调用，step重新执行。fallback对应Native20单次QA，不用DCF答案。
三集canonical1→10→100全部完成，workers5、dataset串行，hash/content only，Gold生成后评分。7项无模型测试通过；Native20每题唯一20keys与pool一致/原payload/model/runtime/index/text hash均核验；每步20段与累计历史检查通过。无新检索/模型权重加载、无外部API、HTTP/截断错误停止，无网络重试。

## 100题结果

| 数据集 | Native20单次EM/F1 | Native20逐步EM/F1 | ΔEM/F1 pp | DCF逐步同prefixEM/F1 | Native完成/回退 |
|---|---|---|---|---|---|
| Hotpot | 64/79.3912 | 66/78.5467 | +2/-.8444 | 65/79.5039 | 65/35 |
| 2Wiki | 56/62.7548 | 61/67.0881 | +5/+4.3333 | 63/71.1238 | 50/50 |
| MuSiQue | 24/35.7914 | 27/39.0646 | +3/+3.2732 | 28/40.0656 | 27/73 |

相对各自Native单次，F1 paired bootstrap95 Hotpot[-3.267,1.067]、2Wiki[-1.5,10.667]、MuSiQue[-1,7.914]；每指标跨3集Holm后均不显著，不称等效。2Wiki EM8题升/3降，MuSiQue4升/1降。fallback题没有新答案，不能当机制成功。
相对DCF逐步，同plan下Native完成率65/50/27 vsDCF71/58/29，并没有更高。DCF完成→Native失败10/13/8题，DCF失败→Native完成4/5/6题，显示多上下文可能帮助也可能干扰；候选集合非包含关系，不能全部归因SEF误删，不能因回退推断gold缺失。
实际新增749step（270/270/209），0plan；3,828,113 token（输入3,783,653/输出44,460）。比DCF逐步r1总2,222,397 token更高，但不是端到端时延或费用对照；本次计划缓存部署需另计。0HTTP失败/重复/漏题。所有证据指标原序不变，完整向量见各summary。

## 审计与结论

报告SQ02-native20/REPORT.md；audit.json包含对Native单次、对DCF逐步两套配对统计、同题完成状态转移和完整history/context。bootstrap10000 seed42，EM exact McNemar/binomial、F1 Wilcoxon，探索性。测试已多轮暴露，不作为独立泛化证据。
当前selection hold待全量授权，不晋升、不改论文；通过门禁只代表未触发-2pp F1/-5pp EM退化阈值。Native20未展现比过滤context更好的最终逐步成绩；单次到逐步2Wiki/MuSiQue均值正信号值得进一步确认，但CI跨0。full未授权/未运行。
