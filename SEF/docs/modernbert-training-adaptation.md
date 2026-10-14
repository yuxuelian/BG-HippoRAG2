# ModernBERT-base SEF训练脚本适配

用户要求复制BERT训练脚本并适配ModernBERT、共享配置。本轮不启动完整训练，不加载模型权重。rollback570595f65c9c2cecbfbc9f8e63e3b9b688f870dc。

## 文件

- 15_train_sef_modernbert.py：复制03_train_sef_bert.py后适配，保留旧入口不变。
- shared_train_config.yaml：公共优化/训练/输入模板/选模设置。
- modernbert_train_config.yaml：extends共享配置，ModernBERT-base/v4/2048/sdpa/gradient checkpoint。
- bert_shared_train_config.yaml：可选BERT共享配置profile，供新入口使用；旧BERT入口不解析extends，历史配置不变。
- sef_train_config.py：递归合并配置、循环检测、相对路径按项目根解析。
- sef_modernbert_selection.py：兼容编码器分类权重的召回约束选择，阈值网格步长取共享配置。
- test_modernbert_training_config.py：4个无需加载权重的配置/分词/顺序测试。

## 保持与差异

保持epochs6、lr2e-5、weight_decay.01、warmup.06、seed42、正类权重2、保存每280优化步、验证总体正例召回>=98%/子组>=95%。ModernBERT microbatch8×accumulation8=effective64；BERT32×2=64。ModernBERT最大2048、动态padding无截断、attention sdpa、gradient checkpointing开启。设备由共享cuda_visible_devices指定（默认物理0）；启动训练前仍必须检查占用，不自动停服务。

新增数据READY/manifest/tokenizer/model_type/max_positions、问题hash隔离检查；恢复identity含seed/model config/tokenizer/attention/mixed precision/gradient checkpoint/trainer hash。修复原复制逻辑checkpoint.parent.parent错误，恢复到checkpoint.parent。

输入分类标签0删除/1保留；AutoModelForSequenceClassification从MLM基座添加随机分类头，首次新分类头警告正常，不代表缺文件。未实际加载，因此现代transformers/PyTorch运行兼容性仍需前向/反向试验。选模不照搬固定BERT阈值，使用共享验证召回约束确定候选阈值。

## 已运行验证

flagembedding环境：ModernBERT --validate-only通过（54000/6000，max2048，844updates/epoch，5064total，19step checkpoints+best<=20）；BERT共享profile同样通过；4个unittest通过；py_compile/diff check通过。无CUDA或权重加载。

## 命令

```bash
/home/kaibo/miniconda3/envs/flagembedding/bin/python SEF/ft_script/15_train_sef_modernbert.py --validate-only
# 下一步允许训练时才执行；本轮未执行：
/home/kaibo/miniconda3/envs/flagembedding/bin/python SEF/ft_script/15_train_sef_modernbert.py --dry-run
/home/kaibo/miniconda3/envs/flagembedding/bin/python SEF/ft_script/15_train_sef_modernbert.py --run-name modernbert-base-v4-recall-seed42
# 恢复（总epochs/config必须一致）：
/home/kaibo/miniconda3/envs/flagembedding/bin/python SEF/ft_script/15_train_sef_modernbert.py --resume-from SEF/outputs/modernbert-base-v4-recall-seed42/checkpoint-step-00000280
```

训练是模型拥有者，可加载本地权重；未来实验推理端须调用独立模型服务，不复制加载多个分类模型。数据、模型、训练outputs不提交。
