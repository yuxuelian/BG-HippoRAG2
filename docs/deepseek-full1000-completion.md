# MuSiQue / 2Wiki DeepSeek full1000 completion

三份历史分解JSONL已覆盖shared/00_1000_query并逐字段核对原始记录；后加native_top20_cache，每库1000题，原字段/分解/ID/顺序均保留。只投影id/question及按ID绑定decomposed_questions供推理；未新增分解调用。HotpotQA仅构建Native缓存，未重跑QA。

MuSiQue先完成六主/控制臂及四敏感性臂各1000题，再完成冻结Native起点配对与Native10覆盖各1000题。结果在experiment/experiment_results/dense-egr/musique-deepseek-full1000-v1/，敏感性在同级带k1/k5/b1/b3名字的目录。五表MuSiQue值及解释已回填父目录manuscript-zh.tex，备份review/musique-full1000/before.tex。SF1保持空。

此后启动2Wiki，同一参数化主脚本run_musique_deepseek_full.sh two_wiki及run_deepseek_supplement.sh two_wiki；10线程、一个只读索引、臂间串行。全部十臂各1000题完成、QA/事实过滤usage errors=0，全部10000题次初始缓存命中。Native5/DCS/EGR/Dense+EGR EM=54.9/57.5/64.1/64.7。配对Native54.9→EGR63.4，85胜915平0负，增量CI[6.8,10.3]百分点。完整来源two_wiki-deepseek-full1000-v1及scored同名目录。2Wiki论文回填不在此次明确任务范围，表内历史100题已明确标识，完整1000产物留供下一步回填。

两数据集final-audit.json重新核对十臂各1000唯一ID、配对1000、覆盖1000、无失败ID及实际用量；三库3000缓存内容hash及历史字段逐项核对通过。MuSiQue配对由串行改10线程断点续跑，保留47题，中断时一次请求未完成，prior attempted/completed差异保留，不当作零成本。Native10先317题真实检索后以新缓存续跑，故为混合来源覆盖结果，不声称全1000来自同一次冻结检索快照。

路由修复只涉及代理空闲tie-break，6:3容量不变；实际计数已验证双卡分配。2Wiki在线延迟是缓存命中的warm初始检索口径，不能和MuSiQue冷检索耗时直接宣称加速。EGR桥接查询仍真实检索。外部参考基线和HotpotQA旧Qwen分解不属于统一DeepSeek配置对照。

未提交数据、索引、日志或用户新建dataset_paper/、experiment2/内容；论文保留用户未提交修改。
