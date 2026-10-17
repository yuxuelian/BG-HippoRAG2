# 旧版DSRR workers8续跑

用户要求每arm8线程。仅execution topology变更，arm/dataset仍串行，一个共享只读index；不新开质量候选/重跑gate/重做成功题。旧source72dd72d保持rollback。停止自有controller768679/dataset768681，输出不覆盖。

runner支持8 workers参数，保留旧semantic contract/fingerprint，经显式source hash授权记录workers8-execution。source仅runner operational migration，原旧DSRR engine/模型/检索/预算/评测不变。controller改8，已有success按原identity跳过，失败题读取已有request cache避免盲目重发。runtime新controller副本独立，原controller不变。

暂停时系统available5Gi/swap19Gi；不增加索引副本/并行dataset。selection hold，未宣称速度或质量收益；仍需实测并发峰值与内存。
