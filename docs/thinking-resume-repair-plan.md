# thinking smoke100恢复修复
rollback7e93f9c；用户要求修报错并恢复。新resume_online/queue_resume不覆盖原runner/contract，运行身份单列；原source逐文件hash必须匹配，结果字段相同。配置仍planner thinking true、QA false，共享max_tokens10000不提高。
已完成98success保持原item、响应及指纹，不重复请求。两failed item显式retry-authorizations各允许一次，旧failed与旧未收content请求保留retry-history/previous-attempt，不视为0成本；已完成decompose/review等请求精确payload复用，只重试未完成阶段。二次失败不再自动retry。
修统计：只用成功ID对齐gold/答案，失败/未知metadata分开计数，unknown usage不记0；有失败summary needs_review_incomplete_items，不伪通过100。每阶段按canonical1/10/100，原完成stage直接复用；失败100报告并允许测试下个数据集合法smoke1/10门禁，不全量。
修预算：glob原漏了qid目录，改跨thinking所有owner实际sent记录合计上限900，历史重复尝试也计入，不能900/数据集。预计当前244记录+两恢复阶段及剩两集最多600个分解/审核/修订，在900上限内，未知旧用量仍单列。零新模型/索引修改，不触动旧成功。
- [in_progress] AST/source兼容预检、源码冻结、恢复启动
- [pending] Hotpot两failed一次恢复+统计，2Wiki/MuSiQue1→10→100
- [pending] 完整计数、成本与组件收益审计；无full授权
