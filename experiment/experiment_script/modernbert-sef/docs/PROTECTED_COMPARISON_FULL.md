# 5+5保护三组full比较

rollback baseline 2ce13748c881926a913fcaade0d32f9932db47a0。
用户授权『再次进行 Native Top20+SEF->Topx 与 Native Topx 以及 Native10+Dense10->SEF->Topx 三组比较显著性』，沿用此前本任务直接full授权，human_authorized_gate_skip1/10/100。3组×3数据集×1000=9000条件，上限9000初次QA+9000次严格条件格式恢复；实际相同payload成功响应去重复用，无外部API。

## 固定配置

ModernBERT Dense step1742、等权1:1、tau.009；native_keep_top_k5/dense_keep_top_k5。Native保护PPR前5，DCD保护Native前5及reranked Dense前5并集。保护key零评分；未保护候选读取原始同checkpoint/index/runtime/顺序指纹核验过的全池连续概率，无新权重加载、无新score API。结果owner sef-protected-comparison-full-01，14/15及helper冻结副本，绝不覆盖此前输出。

## 三组

A native-dense-sef：Native20只过滤rank6..20。
B native-at-xN：按本次A逐题数量取Native前缀，验证同池、等数量。
C dcd-dense-sef：Native10+reranked Dense10合并、保护各分支前5后过滤。

只A/B是严格等数量；A/C和B/C保留数可不同，报告完整策略对比，不将收益全部归因过滤。不暗加DCD等数量第四组，不按答案挑结果。

## 统计

三组两两比较，EM/F1/FCR；F1双侧Wilcoxon，EM/FCR exact McNemar，paired bootstrap10000/seed42 CI。主Holm校正每指标9个检验（3对×3集），同时保留每对跨3集Holm值作为次要兼容口径，不按哪个显著选择报告。报告EM/F1/ER/FCR、Recall1/2/5、K、最终成功prompt与累计调用消耗分离。native-xN每题引用本次A的成功item计数，绝不沿用先前xN。

Gold仅各arm完整QA后离线评分。协议失败停止，保留成功items、原请求与一次格式恢复usage。preflight H两模式1000候选及索引文本核验通过，6个保护单元测试通过。新候选选择的质量是否提升待full，不先改论文、不宣称显著。
