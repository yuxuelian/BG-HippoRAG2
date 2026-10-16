# DeepSeek问题分解与Qwen QA分离

baseline68388b3。用户指定planner=`deepseek-ai/DeepSeek-V4.1-Flash`，QA保留Qwen3.5-9B-AWQ-4bit；已实现可配置独立planner，尚未真实调用DeepSeek。检查当前进程环境无DeepSeek/SiliconFlow/OpenAI凭证或端点配置；模型名不能推断提供方/URL。需要用户提供API base URL与凭证环境变量名（不要提交密钥）。

## 现在可修/已接入
- plan调用单独路由：planner仅收到原问题，不收到context/history/gold；answer/seed/fallback仍原QA callback。
- 加强通用分解提示：保留身份/时间/比较方向、明确依赖、避免猜实体/多余限定/混淆实体类别；不硬编码测试题答案。
- 新配置planner_model_name/base_url/api_key_env/json_mode；JSON object模式显式注入schema，不假设提供方支持strict schema。响应字段/数量/重复/引用等原校验保留。
- credential只读环境变量，禁止URL中明文凭证；不跟随重定向、不自动重试、不静默替换模型。默认没有planner配置时保持同模型分解，不能把未配置称DeepSeek。
- planner没有本地tokenizer时不使用Qwen tokenizer冒充精确DeepSeek计数；仅原问题字符上限和输出budget守卫，实际usage由provider报告。QA预算依然精确Qwen tokenizer。

## 可改善但无法靠换模型保证
- 分解语义精准度、指代/比较约束、过度分解：强模型+结构化计划+独立语义审阅/开发集覆盖验证，不仅依靠JSON合法。
- 种子重复：单独增加retrieval_feedback/failure_type和有依据resolved_subquestion；本次未混入修改，先验证planner单因素。
- 自信错误及历史误绑定：引用grounding/矛盾检测/受限修订，但LLM审核不等于真值。
- context中的事实已找到仍拒答：需要reader/generation针对性诊断，换planner不能保证。

## 当前不能用提示词直接修复
封闭语料不存在的事实、真正歧义/标注问题、模型窗口硬上限、检索索引缺失、错误金标准；分别需补充合法语料/声明不可答、澄清/审计、预算或独立压缩策略、索引修复、人工评价校验。禁止靠猜答案或测试gold补规则。

## 验证与成本
24项相关模型/API-free测试通过，真实DeepSeek调用0。新增独立planner调用每题默认1次，不替换Qwen QA或seed。先取固定首1/10验证；如非loopback，>20次新调用前明确预算批准。当前未提供端点无法服务预检/评估效果，不冒用模型。

CLI参数示意（必须替换真实URL和环境变量名）：
--planner_model_name deepseek-ai/DeepSeek-V4.1-Flash
--planner_base_url https://YOUR_PROVIDER/v1
--planner_api_key_env YOUR_PLANNER_KEY_ENV
--planner_json_mode json_object

整个候选改变了planner和分解提示，实验需说明二者为整体改动；若需独立归因，再设置同提示Qwen vsDeepSeek对照。历史NR01不能原位续跑，新candidate新owner，同canonical前缀重新门禁。
