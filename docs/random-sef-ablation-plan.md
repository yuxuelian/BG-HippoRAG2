# Random-SEF模型替换消融

仅替换过滤模型，保留现有Dense-SEF step2520、共享modules配置和所有旧结果。随机模型是新增独立模型，不覆盖best或主checkpoint。

## 协议

- 数据：既有Random控制train54k/dev6k，与v3相同正例/query split/hop配额/XML/512和排除规则，结构审计已通过。
- 训练：从同一基础BERT初始化，seed42、6epochs、batch32/accum2、正类权重2、AdamW2e-5等与Dense完全相同。
- 部署选择：固定threshold0.2，在同一策略下总体recall>=.98、子组>=.95，最大化弱负例删除，tie recall/AUROC/early step。没有可行checkpoint则hold，不根据测试Gold调阈值。
- Dense现有模型可作为既有参考；严格复用前需核对实际run_manifest/config/data/选择身份。Random和Dense验证负例分布不同，分类F1不可直接当等难度收益证明；端到端同候选消融是主证据。
- 测试臂：Native20+Random-SEF与Native20+Dense-SEF；DCD+Random-SEF与DCD+Dense-SEF。题序、候选池、QA配置/提示词/恢复策略一致。Random端也报告误删gold、链破坏、context/prompt token与分类成本。
- 服务：独立端口12004，不重启12003或替换共享checkpoint；无模型/索引客户端重复加载。

## 命令（顺序执行，非自动授权full）

```bash
FT=/home/kaibo/miniconda3/envs/flagembedding/bin/python
PY=/home/kaibo/miniconda3/envs/dcf-rag/bin/python
R=SEF/outputs/bert-base-uncased-v3-random-negatives-recall-seed42
O=experiment/sef-budget-controls/results/random-sef-new-v1
F=experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/paired-2x2-sef-v3-threshold020-full-v1

# 需要CUDA0足够空余，不停止其他模型服务抢资源。
CUDA_VISIBLE_DEVICES=0 $FT SEF/ft_script/03_train_sef_bert.py --config SEF/ft_script/random_control_train_config.yaml
# trainer生成所有checkpoint验证概率；独立离线固定0.2选取，不覆写best。
$PY SEF/ft_script/12_select_fixed_threshold_control.py --run-dir "$R" --output "$R/deployment-fixed02.json"
# 从deployment-fixed02.json selected.checkpoint读取路径设置CKPT_RANDOM。
CUDA_VISIBLE_DEVICES=1 $FT SEF/ft_script/sef_inference_service.py --port 12004 --checkpoint "$CKPT_RANDOM" --device cuda:0

# 先原生前1题过滤快照，再同期QA；DCD改family及source为dcd-all。
$PY experiment/sef-budget-controls/filter_model_control.py --dataset hotpotqa --family native \
 --source-dir "$F/full/native20/hotpotqa" --selection "$R/deployment-fixed02.json" \
 --endpoint http://127.0.0.1:12004 --limit 1 --workers 3 --output "$O/filter-smoke1/native/hotpotqa" --execute
$PY experiment/sef-budget-controls/run.py --dataset hotpotqa --family native --mode sef \
 --source-dir "$F/full/native20/hotpotqa" --sef-dir "$O/filter-smoke1/native/hotpotqa" \
 --config "$F/configs/common.yaml" --limit 1 --workers 3 --output "$O/smoke1/native/hotpotqa" --execute
$PY experiment/sef-budget-controls/score.py --dataset hotpotqa --run-dir "$O/smoke1/native/hotpotqa"
```

固定前1/10/100质量门控后再批准full。过滤snapshot没有QA答案，不能直接计EM/F1；必须通过run.py重放后评分。budget summarize对不同SEF参考目前会拒绝比较（这是原同预算身份检查），因此Random-vs-Dense全指标配对汇总仍需专用入口，不绕过该检查。

## 当前状态

已新增独立训练配置、固定阈值选择入口、HTTP过滤快照入口；静态检查通过，但Random模型未训练、过滤入口未做真实接线验收。本次CUDA0仅空余1777MiB，不能启动训练；未杀服务或修改显存配置。本方案不承诺Random-SEF更差/更好，也不把未跑槽位填成结果。
