# 测试阈值敏感性直接full授权

用户在Hotpot两模型10题质量回退报告后明确指示『请直接进行full实验』。绑定本次描述性测试敏感性：3集Hotpot/2Wiki/MuSiQue、两模型等权ModernBERT step1742、各4tau、每条件固定canonical1000、workers5、SEF CUDA1/max2048/batch4。Dense0/.003/.009/.03；Random0/.2/.569/.85。正式Dense.009/Random.2固定，无测试集选参、不运行DCD实验。

human_authorized_gate_skip：跳过smoke100；另外两数据集没有既有smoke1/10，用户明确direct full范围下如实记略过，不冒称通过。廉价preflight、模型身份、Gold隔离、候选/索引hash、成功item恢复及请求记账不能略过。

rollback fcd7bd46a1ac2d09aa1879059ccd8ed42d01dd85。测量脚本保持既有版本，原Hotpot10题每条件直接恢复成功item，不重复首题。其余每数据集独立读候选文本，不加载向量索引或模型于客户端，三集串行，两分类模型服务串行。

最大24000 QA条件，已有80成功条件（其中61真实QA）复用，新增最多23920 QA调用；同输入跨tau可继续去重。分类评分总120000候选对，已有400成功score复用，最多新增119600 HTTP分类请求。全部localhost，QA9999/temperature0/max2000/thinking两开关false，无外部付费API。没有自动QA重试/无限修复。非gold删除不是人工噪声率。

已知Dense.009的10题EM/F1回退且gold完整，Random高tau亦回退；此次允许完整描述这种波动，不推广质量冠军、不改prompt或挑答案。失败/超2048/身份不匹配/未知响应等停止并保留输出。结果只在experiment/experiment_results/sef-test-sensitivity-01。论文暂不自动更新。
