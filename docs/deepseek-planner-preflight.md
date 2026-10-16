# DP01 DeepSeek独立分解服务预检

使用共享common_config.yaml的model.siliconflow_llm：deepseek-ai/DeepSeek-V4.1-Flash，https://api.siliconflow.cn/v1。凭证仅内存读取共享.env中的SILICONFLOW_API_KEY，无密钥输出/提交/持久化，无共享配置修改。
外部预算预声明5次，无重试。执行2个虚构问题+三集canonical首题，5次全部正常JSON/usage/finish stop。共1893tokens（input1709/output184）；QA调用0，仍Qwen3.5-9B-AWQ-4bit。不是RAG smoke gate或EM/F1结果。
synthetic依赖/比较和2Wiki、MuSiQue首题分解方向基本合理；Hotpot首题第一问仍重复已给出的成员列表（Who are the members ...），没有直接识别乐队，提示语虽禁止tautological仍未完全遵守。因此不声称换模型解决所有语义错误，应进一步审计问句信息增量/目标依赖，不能把JSON合法当准确分解。
源experiment/experiment_script/diagnosis/DP01/smoke_planner.py；输出experiment/experiment_results/diagnosis/DP01/items与summary.json。所有问题/响应有checkpoint，重跑成功项跳过，不重复外部调用。总5次完成；>20次新外部调用必须批准，当前未批量执行。
下一建议冻结同QA/索引/初始候选/seed参数，对同canonical前10先比较Qwen与DeepSeek计划，再按门禁完整QA；三集10若新增DeepSeek30次需明确批准预算（先前3个首题可复用需完整plan提示payload核验）。provider返回模型身份可从各metadata核验，不推断底层权重证明。
