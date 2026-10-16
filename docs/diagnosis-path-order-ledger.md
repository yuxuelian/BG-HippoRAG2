# D03槽位约束路径绑定与局部交换台账

rollback:027d92c；candidate freeze:d1e8871；质量champion不变。
假设/预算/机制见experiment/experiment_script/diagnosis/D03/PLAN.md。仅最终原证据集合排序，不改原文/QA提示，无reranker；proposal最多3500、verifier600、最终QA2000，Qwen3.5-9B-AWQ-4bit loopback9999，thinking双false。每题最多proposal/verifier/QA各1+一次限定恢复。三集canonical首1/10/100，workers5，数据集串行；未授权full。
源scripts D03，输出experiment/experiment_results/diagnosis/D03。共享索引只读hash_id/content，不加载向量/模型，Gold生成后离线评分；原DCF reference payload/model/index/文本hash逐项核验。

## 验证结果

三集各1题和10题完成，30题零路径接受、零交换、零verifier。所有QA精确复用原序，EM/F1/ER/FCR完全相同：Hotpot60/78.67/95/90，2Wiki80/80/97.5/90，MuSiQue50/54/70.83/50。只说明保守拒绝未破坏原序，不证明方法有效。依据预声明零干预门禁hold_no_intervention，不运行100，不晋升、不改论文。
30个proposal调用，0新QA/恢复/reranker/SEF，80997 token（输入74267、输出6730），0HTTP失败。7类原因：abstain16、首主体不等锚点6、连续绑定断裂3、锚点/目标词未逐字2、hop数1、实体支持1、quote非逐字1。

## 失败归因与允许后续

真实问题未激活，属于表示/机制覆盖限制，不是答案质量下降。proposal常输出事实自然方向，validator只允许从问题锚点正向链；描述性锚点和别名没有经过身份映射；比较题需分支但本协议明确不支持；MuSiQue9/10直接abstain，不能视为证据不足金标准。不得通过降低gold标准或接受断链来制造激活。
6项无模型单测通过，synthetic path支持局部交换且不移动其他段落；但真实语义verifier和交换收益未验证。后续需在训练/dev fixture设计可反向traversal和有出处的anchor/alias绑定，源冻结后同canonical前缀重测。当前未执行额外候选。
报告D03/REPORT.md、审计原proposal/reasons D03/audit.json；运行summary/paired-audit逐阶段保留，项目metrics register登记。分析脚本analyze_path.py，零新增模型调用。selection hold_no_intervention。
