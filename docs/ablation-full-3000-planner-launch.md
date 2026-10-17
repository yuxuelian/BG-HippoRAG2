# ABL01全量消融启动登记

用户最终预算：问题分解全局复用、最多3000次DeepSeek调用。已取消外部审核/修订/自动重试，单dataset/query原问题一次分解在4个DSRR on组共享；全owner external-call-ledger锁内原子预留，失败/未决占用额度，不按worker或arm乘数。
源冻结57fb145，启动前接线修复1b53da0（缺BaseConfig导入，修复前QA/外部调用均0，旧预检/失败日志保留）。三集索引/模型/tokenizer预检通过。已正式运行owner experiment/experiment_results/ablation/ABL01，当前Hotpot/C000 success逐题落盘，workers5；单索引/数据集，三集串行8组各1000=24000问题条件。新外部3000硬上限，兼容历史raw decompose可减调用，不能用reviewed/repaired final计划代替。
DCD全局开关：初始on15/5、off20/0；rescue on5/5、off10/0（均无SEF）。SEF仅初始Native独占尾部，Dense全部/Native前5免评分。DSRR整体含当前解析/失败反馈/路由/补检索，不拆补丁消融。planner读取ds_llm thinkingtrue/Qwen读取generate_llm false，思考输出budget10000。
全量大小门禁按用户直接full豁免，旧2Wiki10退化和MuSiQue10不完整状态保留，不声称通过。live HTTP/JSON/截断/未知请求等协议错误仍停止并保存，不无限自动重试。不中途调整配置或根据gold改答案。
日志ablation/ABL01/logs/controller.log和<dataset>-full.log；进程PID写logs/controller.pid；成功item每dataset/condition/items，完成summary-1000.json。本次不宣称已全量完成/有效，不更新论文。输出/数据/索引/日志/密钥不提交。
