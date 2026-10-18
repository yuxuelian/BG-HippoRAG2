# R8 held-out 101–200配对比较

## 范围与身份

两组均新执行HotpotQA canonical第101–200题，各100条，与开发前100 ID重叠0；逐对核验问题ID、初始Native5段落及顺序100/100一致。不是前100 baseline对后100 JCR。问题分解复用既有question-only数组，旧Gold不进入运行。初始排名为历史冻结回放，补检索live。

JCR引擎及R8推理/校验提示词保持冻结（9cad1dc）；运行器22fe249新增offset/DIRECT时漏接上下文及callback，496f8d4/8184de0修复；3710aca将DIRECT协议失败保存Unknown，保持100分母。JOINT100份已完成结果保留，manifest记录仅操作修复兼容fingerprint，不覆盖旧manifest。不是两个arm从同一运行器提交从零完整复现。

## 指标

语义：EM1直通1，仅EM0裁判siliconflow_llm，DIRECT47次+JOINT35次成功裁判；已保存200评分记录。Gold冲突并集4题统一剔除，两个arm用完全相同96题。原100 EM不改。全100语义占位0不是Gold冲突正式成绩，不作为主结果。

| 指标 | DIRECT Native5 | JOINT R8 |
|---|---:|---:|
|EM（100）|53%|65%|
|语义得分（共同96）|75.5208%|89.5833%|
|初始Gold Context Recall（100）|88.5%|88.5%|
|最终工作库Gold Context Recall（100）|88.5%|95%|
|完整Gold覆盖FCR（100）|79%|90%|
|协议失败Unknown（100）|1|0|
|QA/seed/联合/校验调用|102|239|
|输入token|112802|518499|
|输出token|1753|48746|
|总token|114555|567245|

语义增益+14.0625pp；paired bootstrap10000/seed42 CI[+5.2083,+22.9167]pp；18胜74平4负。EM+12pp，最终Recall+6.5pp，FCR+11pp。Token4.9517倍，calls2.343倍。模型token缺完整检索fact/embedding成本，非端到端总费用。调用数是逻辑usage，响应缓存复用/恢复不等同新HTTP净账单。不能把judge成本算入RAG；成功judge实际token114567，另1次截断10935token及1次无响应不确定请求需额外列入费用。

## Gold冲突并集

5a7e7ed05542991319bc94c2（杂志比较Gold为片段）、5a8488f45542992a431d1a47（编剧与委托导演关系矛盾）、5a876f785542993e715abf42（问人物Gold是职业）、5a8f7a7055429918e830d230（内阁与医疗机构混淆）。这是裁判flag，不是权威纠正标签，待人工复核；不能静默改Gold。最后一题仅DIRECT判冲突，仍统一两个arm剔除。

## 解释与限制

开发前100 R8语义93.8144%（97题）→held-out89.5833%（96题），不同样本不可直接当配对跌分；held-out自己的baseline为75.5208%，相对收益仍正向。支持“抽象规则版在未用于提示词改写的样本上仍有增益”，不等于证明不存在开发集选择偏差或full一定同幅提升。没有按held-out错误改提示词。

DIRECT使用相同QA模型、输出预算和最小答案规范，但包装为user格式；JCR本身含更多联合/校验调用和专用提示词，属于系统对比，不是只隔离检索因素。DIRECT1协议错误保守Unknown计分；JOINT0协议失败。原文引用验证不等于关系语义正确。

执行有恢复：初始JOINT已完成后DIRECT接线bug修复再继续；裁判先断连，后1条输出token耗尽，严格拒绝原结果，原请求分别归档，按授权显式重发未改变模型/prompt/budget。成功评分与生成未重跑。模型revision后端批次未锁定，不能承诺严格逐字复现。

当前selection hold：完成held-out诊断，未自动启动full1000；100题bootstrap未经多重比较校正。现行实验协议要求修复候选回固定前缀门禁；本101–200为用户明确授权的额外held-out评估，不能称替代smoke100或可直接复制101–200去full前缀。

## 产物

runtime：experiment/experiment_results/jcr-heldout-101-200-20261018-v1/smoke-101-200/summary-100.json
逐题配对及范围审计：同目录heldout-paired-audit.json
语义：experiment/experiment_results/semantic-metrics-v2/jcr-heldout-101-200-20261018-v1-smoke-101-200/summary.json、all-items.json。
