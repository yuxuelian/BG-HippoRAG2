# R8 JCR vs Native5 full

授权：用户在前100开发报告、101–200额外heldout报告呈现后要求full。范围HotpotQA canonical1000，JOINT R8 engine与prompt冻结；DIRECT精确沿用native5-v4原transport，与heldout简化包装不同，heldout不混入full。

每arm物理复制各自前100成功item、逐文件sha校验，validate ordered IDs、model/body及Native5；JOINT engine hash匹配；余900执行。旧baseline只读，新的DIRECT后900建立唯一full基线，不重复前100；每arm10workers/单index，两arm串行，不多数据集。Gold仅评分用。full新owner jcr-r8-native5-full-20261018-v1/full。

本机上限JOINT每题7基础判断+7协议恢复+7重整合和恢复+7seed重判和恢复+2最终校验，保守最多58次/题，900*58；DIRECT最多40逻辑调用及格式恢复保守80/题，900*80。仅上界不当预计；actual usage逐题记录，Native fact/embedding单列限制。无自动HTTP重试，不确定请求须单独归档后显式恢复。语义siliconflow配置EM0裁判，最多2000新调用；复用兼容旧评分不重复，允许用户已批准模型审计。judge不计RAG成本。无新的外部分解。

协议失败显式Unknown计分，模型服务漂移/Gold使用/预算失败停止；不在full根据Gold调prompt。完成后共同ID配对EM/semantic/证据/cost/CI及失败报告；Gold冲突并集一致排除，1000全量占位0只作下界不称正式语义均值。token成本区分逻辑usage及新增HTTP，初始retrieval replay+live rescue。源回滚f978877。
