# 历史结果归属目录

实验脚本已迁移至 `experiment/experiment_script/dcfrag/`，本目录不再保存Python入口。

结果、日志、metrics-register保持原位，禁止为源码迁移搬动或删除历史数据。

最新编号入口及迁移/废弃清单见：
- `../../docs/实验脚本迁移编号表.md`
- `../experiment_script/dcfrag/README.md`

主要入口：21单组预算QA、22评分、23配对汇总、24预算验收、25独立SEF过滤、26模型替换汇总、27去重Random full、28条件截断兜底、29安装审计恢复结果。

27使用既有结果目录恢复，只调用缺失项，不重跑Dense参考。
