# DSRR03-think新配置实验登记

用户授权修改实验规程并以新配置启动三集各100题（共300题）。规程rag-experiment-gate由“禁止reasoning”改为“配置驱动”：组件读取自身显式设置，true不再被静默改false；保留旗标一致/类型校验、输出预算、截断与审计要求。代码同步：thinking_config提供归一化与component_generation_body，QuestionPlanner/QA适配器按配置发送；已移除“true即拒绝”的检查。29项相关测试通过。
运行配置：分解=共享ds_llm（deepseek-flash, api.deepseek.com, thinking true, max_tokens10000, DS_API_KEY），QA=共享generate_llm（Qwen3.5-9B-AWQ-4bit本地, thinking false）。分解预算plan_tokens=8000，QA answer/seed1200。DSRR内部审核与至多一次修订属组件内部补丁，不单独归因。
探测确认：thinking响应content为合法JSON，reasoning_content单独返回（本探针reasoning约2468字符、663 reasoning tokens）；分解预算过小会因reasoning占满而空content，故提高预算并把reasoning_content与reasoning_tokens写入metadata审计。
流程：DSRR第三组件整体；初始Native15+Dense5 Native-only SEF快照复用DP02/NR01-r2；每失败子问题最多3轮Native5+Dense5无SEF补检索+重答；off=同初始证据单次结构化QA；on=完整DSRR。canonical1→10→100，workers5，数据集串行，单只读索引。
预算：每题外部=1分解+1审核(+至多1修订)，三集100最多约900次外部调用（EXTERNAL_CAP），无自动重试；QA本地。成功/已响应按contract复用，未决请求停止人工审计。full1000未授权。
结果owner experiment/experiment_results/diagnosis/DSRR03-think；首个smoke-1通过（hotpotqa，分解+审核2次，未触发修订）。三集1/10/100由run_queue受控执行，完成后汇总整体off/on收益与内部执行诊断。
