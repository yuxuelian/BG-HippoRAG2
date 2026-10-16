# DSRR-v2整体组件候选

rollback b3c6150；用户要求先评价后台结果，再运行优化完整组件。当前DP02只有Hotpot100完成，2Wiki仍运行，MuSiQue未扩样。不得宣称全部完成。
旧运行使用qa_rescue.py，不改该文件/已有适配器/旧runner，新增独立dsrr.py避免污染进行中实验。DSRR-v2将解析当前子问题、失败状态反馈、search/recheck/stop作为整体内部补丁，不单独归收益。

完整机制：复用同canonical DeepSeek已完成计划（零新外部调用）；Qwen先按原题/历史/已有证据生成有依据resolved_question及绑定，若无可靠解析则保留原子问题；QA同时见original/resolved。结构化失败类型，路由看已尝试query、新增标题/ID、失败结果、全context和历史。search每次一seed，recheck只一次且必须说明现有支持ID，stop明确退出。重复seed不盲重试、零新增记录、仅搜索消耗最多3轮、每题总调用上限显式40、窗口8000/12288不裁剪。引用ID校验不等于语义保证。不存在gold输入/自动历史重写。

验证对外完整组件：同一初始Native15+Dense5/Native-only SEF，单次结构化QA(off) vsDSRR-v2(on)；同时与DP02旧完整rescue3同样本作开发比较，不列内部补丁消融。单次QA新增提示不同于旧文献baseline，明确语义。所有模型非thinking/Qwen9B，seed/QA本地，planner缓存不是免费部署成本。
先等DP02释放服务完成后再启动本候选；canonical1/10→通过100（不需新DeepSeek，全部旧计划缓存存在才运行），失败/退化hold逐题审计，不full。各dataset串行workers5，一个只读索引实例；新增独立输出DSRR02，不覆盖DP02。
调用预算首10每集off1+on最多40<=1230本机请求（缓存复用减少）；100上限12300本机请求，零新外部分解；实际成本按组件记录，不伪称低成本。计划复用须prompt/schema语义许可，仅使用已保存原计划，不改变其含义。

- [complete] 实现/25相关模型free测试/源码冻结e7a9d5d
- [complete] 汇总旧DP02可用完整阶段：Hotpot100，另两集10；2Wiki80途中外部503停止，5请求不确定，未冒充三集100
- [complete] 新三集canonical1/10完整；Hotpot扩100在39success时矛盾拒答协议中断，保持hold不晋升

整体结果新旧10题：Hotpot50/68.67→50/68.67，2Wiki80/80→90/90，MuSiQue30/37.5→20/27.5；非稳定提升。报告DSRR02/REPORT.md、PREVIOUS_METRICS.md，台账docs/dsrr02-validation-ledger.md。新外部调用0。
