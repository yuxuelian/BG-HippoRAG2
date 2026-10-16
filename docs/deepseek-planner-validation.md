# DP02 DeepSeek分解完整QA小规模审计
rollback27ef278，DP02源码a453eb8。用户“继续”批准最多27新外部planner调用、三集各10，3首题计划精确复用DP01。QA/seed/fallback Qwen不变，初始NR01-r2证据快照完全相同；DeepSeek+通用分解提示同时改变，不能单独归因模型。
Hotpot10旧Qwen vsDeepSeek：rescue0/3均50/68.67，无改善；2Wiki10旧70/70→DeepSeek80/80（两arm均），正向样本不足显著判断。MuSiQue首1通过，10中断，4success不能冒称完整10质量。
外部发出22新请求、21收到响应、1 read timeout不确定，3复用，共已接收新token8010（prompt7185/output825）。不确定ID musique/3hop1__109113_720914_41132，可能provider已执行/计费，未收到usage不能记0成本。没有自动重试或扩大100，余5尚未发。
适配器固定120s未接共享timeout6000是本次中断原因之一；新增planner_timeout配置支持，默认保持120，需后续runner明确传共享timeout，不能通过改HEAD后原contract无审计强行resume。此次修复未重新调用外部请求。无密钥提交/日志输出/共享配置修改。
报告experiment/experiment_results/diagnosis/DP02/REPORT.md和audit.json；原始plans/usage和QA历史在各item/traces目录。planner JSON合法不保证语义，Hotpot仍有重复已知成员的无信息增量分解。selection hold，未改论文/质量champion。
后续恢复需要先处理不确定请求：若provider可查响应则恢复不重复花费；否则明确批准重试该1请求（加剩余5），失败记录保留，执行身份单独记账；不应将重复请求伪称缓存。若继续100需新的外部预算授权。
