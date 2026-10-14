# Random分类器在Dense负例上的交叉验证

用户明确要求检验Random在Dense负例上是否仍有97%删除率。固定等权Random训练step1742、tau.569，不重新选择阈值；Dense v4 dev3000弱负例，三个数据集各1000。正例/问题划分与Random匹配，只负例来源不同，排除最终评测集。此为已训练分类器分布交叉测试，不是新RAG候选/QA实验。

baseline354034ff81b70fca4b8bdf95fece08934af51464。先1/10/100连通性/计数，再执行用户请求的全部3000负例，成功prefix只读恢复。模型服务独立CUDA1/max2048/batch4，客户端只HTTP、不加载模型、label不送入服务。全部localhost，最多3000分类请求（无LLM/QA），逐条原子保存分数与删除决策。原Dense/Random数据模型不改。
