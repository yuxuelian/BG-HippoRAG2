# 分解每题写回及不确定请求重发

用户明确“不要管多少次 不确定请求请单独重发 每题响应则立即回写文件 而不是25题才汇总”。Rollback4db6574，tag baseline-before-decomposition-immediate-write-retry-20261017。
安全TERM停止原三线程PID726185，协作等待在途保存，暂停时Hotpot999/2Wiki917/MuSiQue179，共2095Array。新授权仅3000canonical IDs，已有Array跳过；每个缺失题每次脚本启动最多1个新attempt，包含不确定请求，旧3000累计cap对此离线预处理被明确覆盖；不扩数据/模型/用途，不无限retry。3线程/dataset独立，调用后1s保留。

已sent未知response及对应ledger历史不删除，新attempt独立ledger，旧plan保存plan-attempt-history。成功Array不重复请求。所有请求raw响应首先立即原子保存并fsync，validArray立即逐题JSON原子保存+fsync，再立即完整JSONL临时文件fsync原子rename，每题都写，不再25题。失败也立即汇总/记录，finally再核对。进程中断发生两阶段间隙时itemJSON/原始响应为恢复依据，不因JSONL未写完重发成功题。SIGTERM/INT协作停止等待在途响应及写回。

此次仅执行离线预处理，QA队列仍暂停，Gold不传API，所有共有原数据/index只读。selection hold无质量宣称。
