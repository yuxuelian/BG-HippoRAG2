# 移除旧路径兼容

用户要求实验脚本直接使用新目录，无需兼容。baseline a87582f72ddc252e884466006e8bdc0ab2a391be。

更新run_2x2_acceptance.py/retry_failed_full.py/27_run_unique_random_full.py服务入口为SEF/ft_script/bert_base/08_inference_service.py。shared dcfrag_modules.yaml Dense checkpoint使用SEF/outputs/bert_base/dense/...；Random selection路径用bert_base/random/...，其历史JSON中的checkpoint以basename在新模型目录解析，不改原选择结果内容。

删除root sef_inference_service.py兼容链接及SEF/outputs根6个旧模型/preflight别名。实际模型/日志已在分类目录，未删除数据权重。公共工具链接继续用于共享实现，不是旧路径兼容。历史结果/日志/config中的冻结路径保持取证，不能直接当新运行配置。

验证：活跃Python/YAML/SH经git grep无旧服务/旧模型根路径引用；新Dense/Randomcheckpoint权重存在；3实验脚本py_compile及git diff --check通过。两组ModernBERT16×4训练仍运行于新目录，未停/重启。
