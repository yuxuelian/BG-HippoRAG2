# 共享测试索引上的描述性SEF阈值敏感性

用户明确只做曲线不选参，后续实验固定Dense.009/Random.2；两个checkpoint均等权ModernBERT step1742/max2048/batch4。基线33f7b7e。之前独立开发索引构建已停止，不再执行，原诊断保留。

43_test_threshold_sensitivity.py执行副本在experiment/experiment_results/sef-test-sensitivity-01/scripts，输出同独立实验。固定Native20快照只读；run-contract fingerprint与shared/02_indexs全部哈希比较，通过才评分。共享runtime仅投影id/question，索引文本精确读取， no vectors/model in client。不得使用旧BERT SEF分数。

Dense grid0/.003/.009/.03；Random0/.2/.569/.85，各自formal不变。新模型每query20pair score一次，阈值曲线复用score；同模型同输入payload合法响应复用，避免阈值相同上下文重复生成。QA model Qwen3.5-9B-AWQ-4bit/temperature0/max2000/thinking两个开关false，localhost9999。模型服务独立CUDA1/batch4/2048/no truncation，异常/超长即停止，不调策略。

先Hotpot两个模型1/10，需模型切换顺序启动服务（不同时重复占CUDA1），成功item恢复。1题每模型最多20SEF+4QA，10题每模型累计200SEF+40QA，首题与相同payload只调用一次。10题质量回退逐题审计，未明确回退幅度不自行推广100/full。用户已知模型并发/后端波动，不称质量结果位级确定。

Gold只在运行结束后评分，报告EM/F1/Recall1,2,5/coverage5/full5/finalER/FCR/K/tokens/request accounting。非gold不是人工噪声真值，删除率主要报告context删除与证据误删。输出是测试描述结果，不用于挑formal最佳tau。

其他用户.gitignore迁移变动未暂存/回退；旧organized不重建。只提交新增脚本/config/计划，不提交运行输出。
