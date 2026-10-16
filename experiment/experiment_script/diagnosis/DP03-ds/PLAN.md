# DP03-ds ds_llm切换预检
用户要求siliconflow_llm替换ds_llm。读取共享ds_llm endpoint https://api.deepseek.com/v1，model deepseek-flash，key env DS_API_KEY；只内存读取、不提交/输出密钥、共享配置不修改。
旧DP02只停止本次owned finish300两个进程，5外部未决请求留原记录（可能已计费），旧成功结果不删除。新模型计划不可与旧结果混称单一配置，独立DP03-ds从首题门禁。QA/seed仍Qwen，本轮初始候选NR01-r2快照不变，旧完整DSRR qa_rescue路径，不启用DSRR02路由补丁。
预算：本次先三数据集canonical首1，每题1个新外部planner，两arm复用，最多3个外部调用，不重试；代码额外20硬上限但不自动用满。三集各100全重跑需300新外部planner、不是旧预算的模型等价续跑；先报告端点/身份/接线后获明确预算确认。QA最多47本机调用/题。
rollback98c5986，数据集串行、单索引共享workers5；只运行首1，无语义质量结论/不自动10或100。source冻结后execute owned scripts，Gold生成后评分。
