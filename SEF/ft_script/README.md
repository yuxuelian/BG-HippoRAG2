# 当前SEF训练与构造入口：ModernBERT 1:1

旧BERT训练/评估/HTTP推理入口及v3数据脚本已归档到`experiment/archives/script-cleanup-20261015/legacy-scripts.tar.gz`。模型权重和历史训练输出保留原位，仅作为来源记录，不再用于新实验。

## dataset（独立从01编号）

- `01_build_modernbert_v4.py`：Dense v4构造
- `02_audit_modernbert_v4.py`：Dense v4审核
- `03_build_random_modernbert_v4.py`：相同正例/query划分的Random控制
- `04_audit_random_modernbert_v4.py`：Random审核

公共工具仍通过相对symlink导入，不复制实现。v4已完成，不因脚本更名重构数据。底层冻结负例索引为只读依赖，旧建索引脚本在归档内，不重新建索引。

## modernbert_base（独立从01编号）

- `01_train.py`：仅允许expected_model_type=modernbert、positive_class_weight=1.0；默认Dense新配置。
- `02_test_training_config.py`：两组1:1/max2048/b16a8/effective128/seed42/6epoch/save134配置校验，无模型加载或API。
- `03_select_deployment.py`：验证19个保存概率集合/权重hash，复核checkpoint选择；不覆盖既有selection。

当前仅两个完整配置（已展开继承，不再依赖BERT配置）：

- `modernbert_dense_weight1.yaml`
- `modernbert_random_weight1.yaml`

```bash
/home/kaibo/miniconda3/envs/flagembedding/bin/python SEF/ft_script/modernbert_base/01_train.py --config SEF/ft_script/modernbert_base/modernbert_dense_weight1.yaml --validate-only
/home/kaibo/miniconda3/envs/flagembedding/bin/python SEF/ft_script/modernbert_base/01_train.py --config SEF/ft_script/modernbert_base/modernbert_random_weight1.yaml --validate-only
```

原训练已完成，勿覆盖outputs或因清理而重新训练。两模型部署checkpoint均step1742；正式推理τ Dense.009 / Random.2，与classifier验证选模阈值记录分开。训练共享工具保留，`shared_train_config.yaml`只是底层历史默认，不是可部署配置；新完整配置不继承它。当前论文实验入口为`experiment/experiment_script/modernbert-sef/README.md`。
