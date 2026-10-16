# DP02 smoke100授权与启动

用户指令“推进smoke-100”，绑定此前提议：三集canonical前100、复用已完成30题、最多270次新DeepSeek外部分解调用，无自动重试、不运行full。授权文件DP02/SMOKE100_AUTHORIZATION.json。
rollback35467f8；本轮编排freeze811be14。源diagnosis/DP02/run_smoke100.py及queue_smoke100.py；执行DP02/smoke100-scripts和smoke100-controller，新执行source/commit/timeout单独记smoke100-execution.json；原contract/items/prefix成功指纹不覆盖。除source_commit/source_hash外结果字段逐项相同，原源码hash校验、adapter仅timeout传递差异逐字核验。
planner DeepSeek-V4.1-Flash/SiliconFlow shared config timeout6000，凭证只读内存；QA/seed Qwen loopback9999，initial Native15/Dense5 Native-only SEF快照精确复用NR01-r2，补检索仍真实5/5无SEF。dataset串行，单索引共享workers5。每题仅一个planner响应两arm共用；全owner锁内270预算检查、started检查点，未知是否完成请求不重试。
Hotpot已通过preserved-prefix/source/model/index预检，smoke100正在处理新增ID；两其他集随后自动串行。日志DP02/logs/smoke100-controller.log及<dataset>-100.log，输出<dataset>/summary-100.json。完成后审计EM/F1/证据/成本/语义计划/重复seed，selection仍hold不晋升，full需单独授权。
