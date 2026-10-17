# ABL02 feedback-v2：预算/反馈/失败隔离修复

- 用户明确“修复 然后恢复执行”；rollback c59683a，tag baseline-before-abl02-feedback-budget-repair-20261017。
- 旧执行停止于Hotpot C001169成功，题5ab9ba6855429970cfb8eb87 Qwen missing_relation循环，finish_reason=length/1200。旧调用/输出全部只读保留，不解析截断答案。
- 新回答和seed输出预算从generate_llm.max_tokens读取（当前2000），runtime识别LLM同样读取；原input8000/context12288不动，DeepSeek planner10000/true不动，Qwen false不动。此次只修输出预算，不额外更改检索上下文输入预算。
- missing_relation schema maxLength96，prompt明确最多8词、仅标签不解释；运行时检查，违规整条拒绝并受限原题fallback，不裁剪。finish length仍协议失败，不接受半截JSON。
- 单条模型输出/schema协议失败独立失败落盘并继续。HTTP/服务/未知缓存/索引身份/预算错误仍停止；连续两个整批全失败（默认10题）停止以防系统性烧额度。外部未知/已预留请求绝不重发。已有失败在新请求版本下仅执行一次，无自动重试循环。
- 5workers单dataset共享index，dataset串行。4组canonical1000，直接full授权沿用，旧1/10/100质量记录不冒称通过。
- 新文件/contract位于ABL02-dsrr-only/feedback-v2/<dataset>，旧contract不覆盖。169旧成功只读引用跳过，输出明确旧1200/new2000异质预算及prompt差异，不称为严格统一配置/配对质量收益。恢复中全局plans/3000 ledger继续同一owner共享，164已预留、剩余最多2836次新增外部调用；无review/repair/外部重试。
- 每组1000对账=success+failed。所有失败题ID列出，答案EM/F1使用1000固定分母，失败记0；失败证据不可观察，证据固定分母数值标为保守下界而非测得召回。资源均值仅成功题，failed请求usage单独raw可审计，不冒称总成本。完成队列如有失败标completed_with_failures，不宣称1000成功。
- selection=hold（工程可靠性修复，未证明质量提升），不动manuscript/不推广champion。旧4组不核验/不重跑。
