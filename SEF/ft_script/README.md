# SEF脚本分类

公共工具和共享超参数保留一份在本目录，各类别通过相对符号链接导入，不复制实现。每类独立从01编号。

## dataset：数据集构造

01_build_gold_context_index.py → 02_build_pair_datasets.py；03_build_balanced_v3.py/04_audit_v3.py；05_build_random_v3.py；06_build_modernbert_v4.py/07_audit_modernbert_v4.py；08_build_random_modernbert_v4.py/09_audit_random_modernbert_v4.py。BGE配置在dataset/bge_m3_config.yaml。

数据输出保留既有SEF/dataset/versions/{v1,v2,v3,v4}与controls/{...}，不搬数据、不混入模型输出。已经完成v4 Dense/Random不用重构造。

## bert_base：BERT-base训练

01_train.py、02_evaluate_checkpoint.py、03_reselect_v3.py、04_plan_negative_training.py、05_run_negative_training.py、06_select_fixed_threshold.py、07_pipeline_v3.py、08_inference_service.py。

配置llm_config.yaml/v3_train_config.yaml/random_control_train_config.yaml在本类别；新输出分别SEF/outputs/bert_base/dense与random。已训练旧模型已移动到对应分类；实验脚本和当前配置直接使用新路径，不保留旧路径兼容链接。旧配置恢复历史run时不要直接使用新的output_root，应显式读取冻结run_manifest。

## modernbert_base：ModernBERT-base训练

01_train.py、02_test_training_config.py；modernbert_train_config.yaml（Dense）、modernbert_random_train_config.yaml（Random）、两个cuda覆盖配置。

公共epochs/lr/seed/正类权重/选择条件仍由root shared_train_config.yaml继承。当前ModernBERT microbatch16/eval16/accumulation4，effective64、max2048；BERT历史microbatch32/accum2未改。

```bash
/home/kaibo/miniconda3/envs/flagembedding/bin/python SEF/ft_script/modernbert_base/01_train.py --config SEF/ft_script/modernbert_base/modernbert_dense_cuda0_train_config.yaml --validate-only
/home/kaibo/miniconda3/envs/flagembedding/bin/python SEF/ft_script/modernbert_base/01_train.py --config SEF/ft_script/modernbert_base/modernbert_random_cuda1_train_config.yaml --validate-only
```

训练输出：SEF/outputs/modernbert_base/dense/{run}、random/{run}；日志/PID在modernbert_base/logs。之前8×8两次中止训练保存在modernbert_base/archived_b8a8，不覆盖、不恢复混入16×4。

推理服务入口直接使用bert_base/08_inference_service.py。script-migration.json登记全部旧→新编号；历史运行记录保留原路径用于追溯，不能直接作为新路径执行配置。公共工具的导入链接用于共享实现，不是旧入口兼容。
