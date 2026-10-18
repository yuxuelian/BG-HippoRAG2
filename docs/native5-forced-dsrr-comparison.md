# Native Top5 vs Native Top5 + 强制DSRR

授权：用户要求比较Native5与Native5强制DSRR。rollback c4a32bb；HotpotQA canonical前1启动、前100审计，不自动full。C000单次直接QA，FORCED当前修复版qa_rescue强制分解链（不先直接回答），可按相同策略补检索。不是最终上下文也限制5；只限制初始工作集。

两组严格共用历史Native20排名前5、同分解、模型/统一最小答案prompt/预算；SEF/DCD关闭。10workers、单只读Hotpot index、arms串行，无外部新分解。沿用Qwen loopback9999、输出2000、input8000、context12288、max40calls、每步3检索，不调prompt/Gold路由。不使用旧Top20 baseline作为本对照H0；本次为新Top5比较键创建唯一C000。

1+100共101题*41=4141次本机QA/seed上限，fact-rerank最多1212另计，embedding/tokenizer另计，无自动HTTP重试。只在本地服务身份/封存索引核验通过后运行，逐题写结果。不重跑旧结果、不加载其他数据集。

主指标EM、Semantic Score、初始/最终Gold Context Recall。继承runner生成的Token-F1仅为历史兼容诊断，不作新主表。裁判siliconflow_llm只对EM0调用，workers3，实际外部预算需计数报告后批准；不混入RAG成本。Gold冲突单列审核，不改Gold/原评分。

owner experiment/experiment_results/native5-forced-dsrr-20261018-v1，复制脚本执行，结果不入Git。smoke100后审计退化题、补检索成败、配对质量及成本，待人工批准后才可full。当前selection=hold。

## v2生成截断修复

rollback=f86ad00。v1 smoke1成功；smoke100 C00099成功/1length，FORCED未启动。异常Jose Baviera题生成2000tokens无关枚举，不截取输出、不丢题。v2将新运行请求统一迁至user prompt_template，单次length后仅一次额外格式恢复（同原输入，不回传错误长输出，不增输出预算、不读Gold）；仍异常停止。每次原失败usage和恢复usage均计成本。新prompt需新smoke1/100，不混用v1的99答案，旧结果保留。每个逻辑调用最多2次HTTP，预算由4141增至8282本机QA/seed上限，fact/embedding另计。无外部judge调用。输出owner ...native5-forced-dsrr-20261018-v2；模型thinking/temperature/检索参数不变。

## v3行协议恢复
rollback f1bfb97；v2 smoke1强制链fallback输出省略字段名，严格解析停止，未执行100。新v3末尾重申字段label；单次格式恢复同时覆盖length和parse失败，仍最多一次，不宽松接受无标签。重新同固定smoke1/100，新owner-v3，旧请求保留。无Gold调参，无外部请求。

## v4保守拒答
rollback b982970；v3启动通过、C00077成功后Unknown+yes冲突导致100停止，FORCED未启动。v4精确识别三行Unknown/yes组合，保守映射为Unknown/no/none，原响应完整保留且事件记录，不把无答案提升为支持答案、不读Gold；两组一致生效。改变语义需新smoke1/100，新owner-v4，不混用旧答案。仍最多一次格式恢复。

## v4 smoke100完成
两arm各100/100、0失败/重复、peak10。EM C00058→FORCED62（+4pp）；Gold Context Recall .885→.94（+5.5pp），FCR .78→.89（+11pp）。calls100→429，token121043→655649，补检索31轮fallback10。成本不含全部fact/embedding，初始检索回放。语义裁判dry-run80新请求（42+38），尚未审批/执行，不能用Token-F1代替主指标，selection hold等待语义审计和full确认。

## v4语义裁判完成
80/80成功，judge deepseek-flash，workers3，token109100单列不计RAG成本。两组同2题Gold冲突（5ac5632e/5ab997ad），原100正式语义均值留空；共同排除后的98题诊断C000=.812959、FORCED=.863980，+5.1020pp，7胜89平2负；bootstrap10000 seed42 CI[0,+10.7143]pp，不能声称稳定显著。原100 EM58→62/GoldRecall88.5→94/FCR78→89保持。诊断产物semantic-metrics-v2/native5-forced-dsrr-20261018-v4-smoke-100/paired-diagnostic.json，selection hold待冲突复核与full后报告批准。
