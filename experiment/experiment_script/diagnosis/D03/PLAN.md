# D03：槽位约束路径绑定＋原位置局部交换

rollback_baseline: 027d92c1affc79e5309fe35637c03c05dfb74713
quality_champion: 不变。候选初始hold，探索性研究（已暴露测试集，不作为新无偏泛化评测）。

## 预声明假设与机制

固定DCF最终集合、原文、最终QA提示/模型。默认原顺序，不执行静态重排或reranker。
一次结构化proposal从问题+候选原文提出单一线性2–4跳路径：问题锚点/目标关系/答案类型、连续subject/relation/object边及每边原文quotes。不支持或歧义/比较/多分支问题明确abstain；不强行生成链。
确定性检查：锚点与目标词组来自问题，路径2–4跳、主体客体字面连续、实体在支持quotes中且quotes逐字存在对应段落、无循环/重复实体、路径段落必须在原集合。
之后独立非thinking verifier检查锚点限定、问题目标关系、实体身份连续、关系方向、答案类型、原文支持与唯一性，所有条件通过才接受。LLM自一致不等于人工金标准或可靠性保证，保留proposal/verifier供审计。
接受后按路径段落首次出现顺序，只替换这些段落原本占据的位置；非路径段落位置完全不动。路径已按依赖顺序时不交换；任何拒绝/歧义保留原序。不是路径前置或集中，不向QA加入任何路径说明/中间答案。

## 验证门禁/预算

三数据集canonical first1→10→100，workers5，数据集进程串行；只读parquet hash_id/content，无模型/索引加载。源scripts复制至D03/scripts运行，输出独立D03不覆盖D01/02。
loopback9999 Qwen3.5-9B-AWQ-4bit temp0/thinking双旗标false；proposal max3500、verifier max600、QA沿原max2000及解析/最多一次原受限格式恢复。只结构化结果，无思维链；拒绝超长/异常协议，不自动网络重试。
每题最多proposal1+verifier1+QA1+恢复1，三集100上限300+300+300+300；未动序直接复用原答案，精确payload匹配其他历史成功时可复用，不把缓存当部署成本。零rerank/SEF新调用。
10题F1下降>2pp或EM下降>5pp即hold，逐题审计不扩100；通过自动100。10题全无接受/交换则hold_no_intervention，不为激活修改同prefix；1题abstain是合法机制行为但非激活验证。full需新授权，不继承D01/D02。
指标EM/F1/ER/FCR/Recall1,2,5/coverage5/full5、接受/交换/拒绝原因、上下文K/字符/QA实际tokens、各组件calls/tokens、并发/耗时/会计/Gold隔离、逐题regression。集合/FCR不变与非路径原位是硬不变量。

## 阶段
- [complete] 实现、6项无模型单测、preflight与source freeze d1e8871
- [complete] 三集canonical1/10；全部零接受/零交换，hold_no_intervention，不扩100
- [complete] 汇总D03/REPORT.md和audit.json，保持hold，不修改论文

30次proposal，0verifier/新QA/reranker/SEF，80997 tokens；所有QA精确复用原序。拒绝/abstain原因详见台账docs/diagnosis-path-order-ledger.md。未有真实在线局部交换，因此不能声称验证收益。首主体正向连续约束与描述锚点/自然事实方向不匹配是当前覆盖限制；比较分支不支持。下一候选需开发fixture先验证反向traversal/有证据的anchor绑定，不按测试gold放宽。
