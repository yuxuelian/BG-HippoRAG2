# ModernBERT Dense/Random双卡训练启动

用户明确要求CUDA0 Dense、CUDA1 Random。baseline e562f926cbbff28c7a02acdb7c93613e4daa5f43。

配置modernbert_dense_cuda0_train_config.yaml extends ModernBERT；modernbert_random_cuda1_train_config.yaml extends Random ModernBERT；两者只覆盖物理CUDA绑定，其余shared学习率/seed42/epochs6/effective batch64/正类2/选择召回约束相同。数据均已审计v4 Dense/Random，54000/6000，max2048，无截断。

预检：CUDA0 RTX3080 20GB约3.3GB为既有embedding/reranker占用，CUDA1 RTX4060Ti16GB基本空闲；不停止其他服务。flagembedding环境各自dry-run真实前向/反向均exit0。MLM decoder.bias unexpected及classifier权重missing是换二分类头的预期初始化报告，不是加载失败。

本次为训练进程拥有模型/optimizer的必要权重加载，不属于实验客户端推理重复加载。每卡一个独立训练进程，不共享模型或optimizer；推理评测以后使用服务。训练数据含弱监督负标签，结果只有训练完成并验证后才能判断优劣，启动不代表性能改善。

输出SEF/outputs/modernbert-base-v4-recall-seed42与modernbert-base-v4-random-negatives-recall-seed42。计划每个5064optimizer更新、每280步保存、终步5064保存、19step模型+best最多20目录。训练日志和PID保存在SEF/outputs/modernbert-training-preflight（不提交）。run_manifest记录物理可见设备及实际GPU名称。未改论文，数据/权重/logs/checkpoints不提交。
