# v4 Random2048数据与ModernBERT配置完成

用户请求Random2048对照及训练配置。baseline6a4856364f545f6648fced936dc37cb860b42266；源码冻结a56f997。无模型/API调用，无训练，旧数据保持不变。

结果SEF/dataset/controls/v4-random-negatives-seed43：train54000/dev6000，每集20000，正负各10000。正例字段/IDs与Dense v4逐项完全相同，所有pair IDs/问题hash/split/hop配额相同；只替换负例采样。随机从train-only context occurrence池抽取，保留pool重复文本频率，不变成unique文本抽样；排除gold/同题/同标题/答案别名/近重复/长度超2048。

ModernBERT tokenizer2048完整XML+special tokens，无截断。train最长1227，>512共687，>1024共7；dev最长1197，>512共68，>1024共1；>2048为0。正例分布相同但负例长度分布可以不同，这是采样策略本身差异，不能声称长度分布完全matched。

audit.json通过原始gold/问题/标签/长度/隔离规则；READY.json可训练。build.log/audit.log保存本地日志。弱负例标签仍非语义无关真值，不冒充人工质检。

配置modernbert_random_train_config.yaml extends modernbert_train_config.yaml→shared_train_config.yaml，只改dataset_root/run_name和0标签文字。Dense/Random的模型、max2048、seed42、lr、batch8×accum8=64、epochs6、SDPA/gradient checkpoint、正类权重2、召回约束均相同。配置--validate-only通过，5064更新、19step模型+best<=20。

运行：

```bash
/home/kaibo/miniconda3/envs/flagembedding/bin/python SEF/ft_script/15_train_sef_modernbert.py --config SEF/ft_script/modernbert_random_train_config.yaml --validate-only
# 后续用户明确启动训练时：
/home/kaibo/miniconda3/envs/flagembedding/bin/python SEF/ft_script/15_train_sef_modernbert.py --config SEF/ft_script/modernbert_random_train_config.yaml --run-name modernbert-base-v4-random-negatives-recall-seed42
```

数据/日志不提交，仅源脚本/配置/本说明冻结。未加载权重或启动训练、未改论文。
