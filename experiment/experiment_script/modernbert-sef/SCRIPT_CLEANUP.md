# 脚本清理与迁移记录

用户授权：废弃脚本全部归档、当前论文必须的脚本保留并从01编号、旧BERT全部归档，后续只使用ModernBERT 1:1。rollback baseline `708bb15f5b7baa4afe955a83efe0f20185d1fc84`。

## 范围与保存

- 原`experiment/experiment_script/dcfrag/`整个旧实验树归档。
- 原`dcfrag-new-sef/`保留43—50及服务的实际运行逻辑为新01—09；所有旧目录原样打包，删除旧源码入口，避免误跑旧总控。
- 原分析脚本依赖旧results/旧config schema，不因名字含analysis就称作现代可用；新10只支持现代success items，新08统计已在最新队列中使用。未实现的hop/长度/来源分解在README明确，不假称完成。
- SEF旧`bert_base/`全部归档；现代训练01/02/03保留，两个1:1配置完整展开，不依赖旧BERT或weight2默认。
- dataset旧01—05 v1/v3入口归档，v4 Dense/Random构造与审核原06—09改为01—04，并修正09动态import的引用。
- 仅为旧dcfrag模块服务的3个测试一并归档：test_truncation_fallback、test_sef_budget_controls、test_paper_offline_analysis；不继续让活动测试import不存在的废弃路径。其历史实现和测试在归档完整保存。ModernBERT配置测试重写为仅现代1:1的轻量检查。

## 归档文件

`experiment/archives/script-cleanup-20261015/legacy-scripts.tar.gz`：两个完整旧实验目录及变更前整个SEF/ft_script（包括symlink），无模型/数据/索引/实验输出。

`experiment/archives/script-cleanup-20261015/legacy-script-tests.tar.gz`：旧专用测试。

SHA256记录与压缩包同目录；不把tar或运行数据提交Git。历史docs复制到新目录docs供溯源，EXPERIMENT_LEDGER及yaml路径映射已更新；历史授权文档文本原样保留，不作为可执行入口。命令编号映射见script-path-mapping.json。

## 不动范围

- 当前`unified-qa-full-01/scripts`冻结副本及进程不动；仍执行原48/49/50。
- 所有已完成run脚本副本、models/outputs/checkpoint、v4数据、冻结候选、shared索引均不动。
- 父仓库论文及原先未提交改动不动。
- root `.gitignore`与旧experiment/organized迁移删除等无关改动不纳入清理提交。

## 验证

新入口AST语法检查；训练配置两组1:1/effective128/max2048/save134/6epoch测试；相对symlink无破损；新队列脚本的内部子进程文件名同步更新。runner_support改用已在真实run验证的目录发现版本（修复源码固定parents在runtime副本中会多一级的问题）。来源archive经tar目录验证和sha核验。正在运行的队列完成HotpotTop5、继续Top10，说明源码归档未影响冻结副本。
