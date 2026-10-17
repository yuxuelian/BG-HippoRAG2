# 离线分解三线程恢复

用户要求暂停串行，3线程各自处理一数据集，每实际调用后等1s，已有Array跳过，重跑处理失败题。Rollback464b41d，baseline-before-decomposition-3threads-20261017。
旧nohup忽略SIGINT，最终TERM停止自有PID696980。暂停1626已保存（Hotpot999,2Wiki627,MuSiQue0），账本1622预留1620responded+2started：历史未知1+停止时在途1。不重发未知，原日志/响应保留。

修改只有离线预处理：ThreadPoolExecutor3，每线程只一个dataset/HTTPclient，无模型权重和索引加载（不违反RAG索引串行规则）。全局Thread Lock+flock原子预留，所有attempt累计3000硬限。缓存Array有效立即跳过/不sleep；每次实际API请求结束后至少1s延迟（含失败）。每25新保存及finally原子JSONL汇总。新SIGTERM/INT协作stop，等待在途请求保存后退出，避免强杀新增未知。

已失败有明确响应但Array缺失/无效，下次脚本运行自动新attempt一次，前次响应保存plan-attempt-history，所有attempt占额度；同次运行不循环retry。started/uncertain可能计费不能自动重发，明确failure且继续。身份异常/5连续失败stop。单线程专有dataset文件写出，预算锁不包网络，不序列化三线程。

剩余新增请求上限1378（含后续失败重试）；已有分解不重复。selection hold，无质量/收益宣称、不改论文或共享源数据。
