# JCR R8 full语义评分完成

对象：旧分支冻结R8，HotpotQA canonical1000；不是feature/jcr-dense-only模块效果。1000评分ID与查询全集一致，无缺失/重复。仅JOINT完成，旧非原生DIRECT评分停止，不将其称原生baseline。

## 结果

- EM581/1000=58.10%。
- 语义裁判：EM命中581直接1；其余419成功裁判。equivalent233、partial19、wrong136、gold_conflict31。
- 排除31个Gold冲突flag后的969题诊断语义均值85.0361%。这些flag待人工核查，不改Gold，不把此称正式1000题语义均值。
- 若全部冲突占位0计入1000，保守数值82.40%，仅下界诊断，不等于冲突已判错。
- 初始Gold Context Recall88.30%，最终保存工作库94.35%；完整证据覆盖FCR89.50%（初始full5=78.30%）。
- 1000输出：answered923、duplicate_seed63、protocol_error14；协议失败保守Unknown计入指标。
- 逻辑QA/联合/校验calls2441，输入5393573/输出499973/总token5893546；补检索237轮。Native内部fact-rerank/embedding未完整并入，非完整端到端成本。
- 裁判成功usage630927tokens，独立不计RAG；多次断连不确定请求原样归档后显式恢复，实际总费用可能更高，不用成功usage冒充总账。

## 前缀与后缀

复用前100：EM67%，有效98题语义93.8776%；新后900：EM57.1111%，有效871题语义84.0413%。前缀质量不代表full，开发/未知样本及Gold冲突集合均不同，不能将前缀平均当full预计。无需进一步生成，所有1000记录完整。

## baseline状态

旧DIRECT51.9%用了SequentialRescue输出约束，不是原生。历史Native5 plain56.3%是另一短答案prompt，不能直接当同配置对照。隔离上游原生qa100验证有输出/解析兼容故障，尚无有效原生full语义baseline，故本报告**不发布相对原生baseline的语义净收益**，不以0%解析错误抬高JCR效果。

原生代码和prompt不改；是否仅调整模型服务thinking以解决兼容性待用户确认。不能据本full宣称质量提升已经完成原生对比。

产物runtime experiment/experiment_results/jcr-r8-native5-full-20261018-v1/full/summary-1000.json；judge semantic-metrics-v2/jcr-r8-native5-full-20261018-v1-full/summary.json与all-items.json。主语义summary保持null表示Gold冲突未处理，85.0361%为此报告另行计算的明确诊断值。
