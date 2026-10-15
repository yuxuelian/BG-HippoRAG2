# SEF分支前缀保护

rollback_baseline: a0f0d06ababdca78a5a9a26b9184ed8baee516bd
用户要求Native/PPR前5及DCD reranked Dense前5不进入SEF，仅过滤其后候选；两个参数独立可调。

## 配置与实现

selected_sef_models.yaml新增sef_selection.native_keep_top_k=5、dense_keep_top_k=5，非负整数，0关闭对应保护，缺省均5。模型、1:1损失、正式阈值不变。

Native20保护Native排序前kN。DCD以graph_top10_passage_keys及dense_rerank_top10_passage_keys的各自前k取并集，不误把合并池末尾前5当Dense前5。分支key必须在去重pool中，重复或缺失拒绝。最终保留顺序依原pool，不按SEF分数重排。已保护候选不调用分类器；仅未保护候选需要评分。全部保护时零score，0/0且全部未达阈值时仍最高分1条回退。

活动01原始敏感性、03固定DCD及Native followup、06低阈值路径均接入公共sef_selection.py；11复制工作区自动带入helper。contract新增保护参数/helper hash，candidate hash包括逐题protected keys，trace包含protected_keys/scored_keys。03逐题数量对照从该run的保护策略输出获取count；不复用已有未保护策略的成功item fingerprint。已有runtime冻结副本与结果不改、不覆盖，不自动重写论文。

## 验证

6个无模型单元测试：Native前5、Dense分支排序与重叠、短池全保护、两参数独立、0/0回退、异常参数/score映射。AST及diff检查通过。

只读1000题三集DCD真实候选预检：保护均值H7.065/W7.510/M7.672；需要SEF评分均值H7.137/W7.716/M7.312。没有加载权重或QA调用。

## 研究解释与后续

Native前5是PPR高排名、Dense前5是reranker高排名，不等价于保证gold或正确。保护的预期作用是降低高排名必要证据误删，代价是过滤率降低。当前selection=hold，未运行新策略QA、不宣称答案提升。

本变化是新的证据选择策略，历史论文结果不能假称由该策略产生。后续需要独立新run重新生成保护后的keys/QA与按其x派生的等数量对照；完全相同payload的成功响应可核验复用。若评分缓存为全pool，可显式剔除protected后用于新选择，不必重推理；缓存为旧未保护子集时应按完整candidate-ID集合验证，不能拿边界脚本的旧pool假设盲复用。正式阈值不按test优化。新run先登记同样本对照及实验授权再执行。
