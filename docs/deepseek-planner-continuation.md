# DP02续跑完成登记

用户对最多6次DeepSeek外部续跑（1个不确定timeout重试+剩5题）回复“继续”。原首4成功MuSiQue item复用；原超时请求移planner-timeout-records保留，新planner-continuation-calls分别记6次responded；共享timeout6000显式传入。rollback b2f24f2，续跑冻结36d873f/b9600c1；首次续跑前source核验发现adapter仅planner_timeout透传变化，逐字限定该差异后通过，未发请求前已修。
三集各10完成：Hotpot新旧50/68.67；2Wiki旧70/70→DeepSeek80/80（rescue0/3相同）；MuSiQue旧rescue0 10/17.5→20/27.5，新rescue3 30/37.5 vs旧20/27.5。初始候选精确一致，QA/seed仍Qwen，planner+提示同时变化，10题不宣称稳定/显著提升。未扩大100或full，selection hold。
总新外部发28（原22+续6，含1timeout未知usage），27response，3DP01首题复用；续6实际2260tokens；全部新已收响应10270tokens，timeout未知不计0；30plans含复用usage11422。Qwen502496tokens单列。密钥未保存/提交。原DP02超时failure日志保留，后续summary完整。
语义边界仍在：Hotpot无信息增量成员问句、The Beach第二问缺国家条件、record-label比较约束可能方向反转、Cream否定操作未明确。新模型不是语义正确保证，需扩样与计划审计。
完整最终报告experiment/experiment_results/diagnosis/DP02/REPORT.md。若下一步三集100，在现30计划基础上最多新270外部调用，不自动启动，需预算批准。不要直接用旧audit_plans.py覆盖最终报告（该脚本为中断时审计，含历史中断叙述）。
