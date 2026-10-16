# 旧完整DSRR完成300题续跑

用户“用旧完整DSRR跑完300题”按前文三集各100合计300解释；不跑新DSRR02路由，不扩每集300/全量1000。rollback e28f0b5，执行freeze07aab8a。
原DP02 Hotpot100完整，2Wiki80、MuSiQue10，共190成功保留；只补110题。105未发外部planner属原270预算余额，5个SiliconFlow503未知请求按本次明确恢复要求单列重试预算。原5请求+预算记录移planner-503-archive保留，不作0成本或伪称没发；FINISH300_AUTHORIZATION.json绑定110上限/IDs/无自动重试。planner-finish300-calls锁内计数。
旧qa_rescue、DeepSeek计划1–4、Qwen回答/seed、Native15Dense5 Native-only SEF初始池、rescue5/5无SEF、参数/提示完全不变；不调用src/hipporag/dsrr.py优化版。成功题和已响应计划/精确payload缓存复用。原contract保留，执行身份finish300-execution另记。
已启动DP02/finish300-controller/queue_finish300.py，workers5，数据集串行，当前补2Wiki。日志DP02/logs/finish300-controller.log与<dataset>-finish300.log；完成后仍各summary-100.json，收益需完整三集审计。外部超时6000按共享配置，不自动retry；服务错误停止。当前不提前宣称300完成或收益，不改论文。
