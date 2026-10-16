# DSRR03-think-r2运行状态与协议修复

用户询问后台是否成功。实际是第二次协议中断，非成功。定位：
1. r1（DSRR03-think）10题阶段Qwen对route返回action=recheck却带非空query_seed，被过严校验中止；
2. 修复：recheck/stop不使用seed，改为忽略并记录route_normalized，不再终止整批；search种子含chunk-或过长则视为该子问题停止并记录，不伪造查询；
3. 单题协议异常改为item-level failed记录（status=failed），不中断整数据集；summary显式报failed/failed_ids并置decision=needs_review_incomplete_items，成功题才计入指标，绝不把失败当成功。
source freeze6794ebc；新owner DSRR03-think-r2，旧r1与更早owner保留。32项相关单测通过。

## 当前进度（运行中）

三集canonical1→10→100，分解=ds_llm deepseek-flash thinking开启，QA=Qwen thinking关闭。
已过：hotpotqa smoke-1、smoke-10均passed。smoke-10：off EM50/F1 65.67 vs DSRR on EM60/F1 78.67，planner20次=28943 token。小样本，不作显著性/泛化结论。
hotpotqa 100进行中：已处理约50题，其中成功45、失败5（单题协议异常，已记录不烧断整批）。two_wiki/musique待排队。
外部调用：每题1分解+1审核(+至多1修订)，上限EXTERNAL_CAP900，无自动重试；QA本地。r1的前置失败请求保留，不计成功。
full1000未授权；当前不修改论文/不晋升。完成后汇总整体off/on收益、失败率、分解审核/修订次数与真实token成本。
