# DCF-RAG实验入口

统一使用编号脚本启动，详见 `../../../docs/实验脚本迁移编号表.md`。

01–16：主消融、评分、分析、敏感性和性能。
21–29：同预算对照、SEF模型替换、去重Random full与条件恢复。

未编号文件是共享实现或兼容模块。迁移不搬动历史结果；同预算/Random结果仍位于 `experiment/sef-budget-controls/results/`。

新实验先 `--help` 核对参数。支持 `--execute` 的入口默认仅计划。旧主runner直接运行，不要误把所有命令当计划。
