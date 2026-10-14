# 阈值敏感性范围更正

用户明确只要求敏感性，不再选参；停止独立开发索引路径，不重建共享或开发索引。原不完整开发索引保留诊断，不作为实验输入。

正式固定参数按此前最近QA诊断建议：Dense step1742/tau0.009；Random step1742/tau0.2。两模型等权ModernBERT2048、batch4。该建议来源是100题验证来源的构造正负pair池QA，不是论文3000评测题；不能在记录中错误写成测试集选择。Random分类验证召回约束选出的原tau0.569仍保留在不可修改deployment-selection.json；正式实验tau0.2为用户固定的实验参数，配置需优先使用selected_sef_models.yaml而不能再从deployment-selection偷偷覆写。

描述性敏感性使用experiment/shared/00_1000_query对应问题、shared/01_corpora语料、shared/02_indexs原封存索引。可只读复用Native20候选，但须验证ID/文本/索引hash；新SEF模型重新评分，一份连续分数复用于tau曲线。不得使用旧BERT分数。正式参数不随测试EM/F1结果改变。

不进行DCD窗口、配额、旁路或纯DCD消融；敏感性队列先Native20固定池，不混入开发语料。完整系统正式结果后续可固定DCD池只替换SEF，这是模型评测不是DCD算法重跑。无需恢复已停止开发索引构建。

本次仅更正配置与计划，不宣称敏感性/全量已执行。原所有验证分析与索引失败诊断保持，论文最终不写版本演进。
