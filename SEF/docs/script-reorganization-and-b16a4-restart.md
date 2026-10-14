# 脚本分类与16×4重启

用户明确要求停止Dense CUDA0/Random CUDA1，改batch16×accum4，分三类重新01编号并分输出后重启。rollback5dd9ace933e788757b68bb57f942bd5bf27f26d4。停止仅PID182171/182172（cmd核验本训练入口）；日志/中止输出保留，未停止其他GPU服务。

新类别SEF/ft_script/dataset、bert_base、modernbert_base。17个编号脚本重新映射script-migration.json；辅助工具/共享配置仍root单份，各类别symlink导入；既有RAG服务路径保留root symlink。不建第四编号类别，不复制公共配置值。

ModernBERT batch16/eval16/accum4=effective64，epochs6/lr2e-5/seed42/正类2/SDPA/梯度检查点/max2048不变。新run名字带b16a4，输出modernbert_base/dense与random，重新从预训练基座，不恢复旧8×8 checkpoint。以前中止run移到modernbert_base/archived_b8a8，旧目录兼容链接保留。历史BERT实际模型移到bert_base/dense或random，同样旧路径symlink保留以维护已有候选模型路径。dataset原位置不变，已构造数据不再执行。

现代配置inheritance和相对路径均测试通过；脚本父级ROOT、pipeline/审核加载脚本、dataset审计引用和tests路径已改。BERT pipeline/旧配置在新路径仅供明确运行，不自动触发历史清理逻辑。

验证：compileall；ModernBERT两个validate-only；配置/长输入collator/顺序4项tests；随机负例两项tests（环境无pytest，直接调用测试函数通过）；dataset7个help/旧BERT train help；CUDA0和CUDA1各16×4 dry-run前向反向exit0。未出现OOM。原分类器新头missing/MLM decoder.bias unexpected为预期加载报告。

新训练启动命令位于ft_script/README.md。run_manifest记录GPU名/physical visible0/1、batch16/accum4。数据/模型/归档/logs不提交，仅源码/配置/本说明提交。未改论文。
