# EM + Semantic Score + Gold Context Recall

用户确认EM=1直接语义赋1，EM=0才调用model.siliconflow_llm；裁判成本不纳入RAG成本，另记实际usage。Token-F1从新评估主表移除，历史输出不覆盖。语义打分非precision/recall公式，不称数学意义F1。

配置当前实际deepseek-flash/https://api.deepseek.com/v1，thinking按配置true，两标志一致，temperature0/max_tokens10000，不静默换路由。外部>20调用须单批预算审批。首次三arm100各40/40/38未EM，共118新调用，无自动重试，不调用EM成功的182题。此次仅dry-run未调用。

语义等价1（别名、上下文已明确单位、无害句式差异）；部分正确0–1；错对象、错关系、答中间实体、比较方向错误、猜错或Unknown0。few-shot在semantic_evaluate.py；固定rubric与版本哈希，保存请求、原响应及每题评分。Gold与问题/证据冲突标gold_conflict并暂停正式语义聚合，不悄悄改Gold也不把异常0当官方成绩。裁判不是绝对真值，需要人工抽检。

Gold Context Recall=去重召回ID与官方Gold ID交集/去重Gold ID数；分别算初始/最终工作上下文，不用召回数直接相除。示例10条Gold命中8条=.8；Gold为空报错，不给虚假0或1。指标只离线使用，不回流运行。

结果独立owner experiment/experiment_results/semantic-metrics-v1/，原始答案/EM不修改。逐题断点按source/request/judge/prompt哈希匹配，成功裁判不重复调用。评估源码当前适配HotpotQA三路item schema，不宣称适配所有历史schema。rollback b61339b。

## 提示词与鉴权修复v2

用户要求任务提示词使用user而非system；含变量必须定义prompt_template并模板渲染。统一技能同步该规则。裁判改为单user消息，string.Template注入rubric与JSON，JSON内部$不递归渲染。新owner semantic-metrics-v2，旧请求保留不改。旧进程仅1个401失败请求，0成功；根因配置api_key为${ENV_NAME}，改按环境及common_config/.env数据解析引用，不执行shell、不打印secret。重启上限118、零自动重试，沿用用户明确重启授权。prompt变动不复用旧缓存。
