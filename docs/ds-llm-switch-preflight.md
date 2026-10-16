# ds_llm切换与首题预检
用户明确将siliconflow_llm换ds_llm；共享ds_llm=https://api.deepseek.com/v1，model deepseek-flash，env DS_API_KEY，未修改shared配置/输出密钥。QA/seed仍Qwen3.5-9B-AWQ-4bit。
旧DP02 finish300 owned进程4070669/4070671已SIGTERM，5未决请求保留SILICONFLOW_STOPPED_FOR_DS_SWITCH.json，provider计费不确定不重发。旧初始/成功结果保留，不与新分解模型混算。
新source freeze38ffb9a，ownerDP03-ds，从三集canonical首1验证，3外部calls均正常、响应model=deepseek-flash，planner总2561tokens（input1181/output1380；含provider计入usage的token，不等同JSON可见长度）；QA两arm完整执行，无首题质量判断。Hotpot计划先识别乐队而非重复成员列表，但不能由单例认定整体更准。2Wiki/MuSiQue首题答案未命中，smoke1仅协议通过。
输出experiment/experiment_results/diagnosis/DP03-ds；每集summary-1/plan response/raw metadata保留。新模型计划不复用旧SiliconFlow，初始context保持NR01-r2一致，无新SEF。
外部预算政策：本次仅3次实际调用；新endpoint/model不能继承SiliconFlow300题预算。三集各100共300新planner，首3可复用，尚需297；如果先三集10需27新外部调用。用户需明确批准新model预算后扩展，不自动发>20批量。当前无后台任务，未宣称重跑300已完成。
