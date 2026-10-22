# 2026-10-22 审稿补充实验

## 范围
原审稿P0不是全部靠增加实验解决。HotpotQA同起点修复已完成，另外两库后台修复另行核验。本入口补P1-3无最终校验器、P1-4 Dense-only，以及P1-2/P1-6的离线成对统计工具。不改变生产源码、提示模板、检索预算或历史结果。

## 设计
- `review_supplement.py --arm dense-rerank5`：每题仅执行一次Dense Top30→Rerank5；同一候选用于Dense-Rerank5、DCS及等K Native-Matched，三次QA串行。DCS仍保留规范Native前5段，等K取同一Native20前缀。三臂共享召回与重排开销，不将该开销重复记为三次。
- `--arm egr-verifier-pair`：规范Native Top5/同初始答案/ID绑定分解→Gate→原生产chain→捕获校验器边界→生产Verifier。保存校验前、后两分支，禁用分支不包含Verifier用量。由于Verifier只在最后调用且不改变之前的链，复用同一链前缀是无Verifier消融的成对执行；不是以历史另一次链作为反事实。
- 默认Gate旁路时两个分支相同、无需新调用。用`--diagnostic-force-repair`显式强制**同一首题**走链和Verifier，只验证路径与采集；输出诊断标记，不混入正式消融。不得挑选后续“更容易激活”的题替代首题。
- 首题仅启动检查，即使答错也不据此调参或判断收益。smoke-1不能作为正式结果；不自动扩大运行规模。
- HotpotQA-only，单进程单只读封存索引，10worker bounded queue，逐题原子success文件恢复。同臂重启仅复用contract一致success条目；变更脚本/生产源树/数据/配置需新run-id。
- 使用原冻结生产提示/解析器，包括其历史JSON字段格式，不为新增实验暗改提示；新脚本不新增模型提示。

## 预算与成本
已有本地服务：Qwen3.5-9B-AWQ-4bit `127.0.0.1:9999/v1`，bge-m3 `:12001/v1`，bge-reranker-v2-m3 `:12002/v1`。预检/models并验证只读索引库存。

Dense首题3次新QA、1次Dense embedding、1次rerank；Verifier默认首题Gate旁路预计0次新调用；强制诊断最多40次QA/20次检索LLM（全局硬预算），含格式恢复，HTTP重试0。缓存初始QA用量单列，不能宣称生产完整在线成本；Embedding与Reranker在HTTP响应边界按查询线程采集真实token；仅当响应确无usage时记N/A，绝不伪记为0。QA统计区分含缓存的逻辑调用/token与排除缓存命中的实际新增API调用/token。已有其他实验占用内存，加载前available低于5GiB停止，不终止其他任务。

## 运行（在jcr-dense-only工作树）
```bash
P=/home/kaibo/miniconda3/envs/hippo-rag/bin/python
S=experiment/experiment_script/dense-egr
PYTHONPATH=src "$P" "$S/review_supplement.py" --arm dense-rerank5 --stage smoke-1 --run-id RUN --workers 10
PYTHONPATH=src "$P" "$S/review_supplement.py" --arm egr-verifier-pair --stage smoke-1 --run-id RUN --workers 10
PYTHONPATH=src "$P" "$S/review_supplement.py" --arm egr-verifier-pair --stage smoke-1 --run-id RUN-diagnostic --workers 10 --diagnostic-force-repair
"$P" "$S/score_review_supplement.py" score --run experiment/experiment_results/dense-egr/review-supplement-20261022/RUN/ARM/smoke-1
```
输出所有权：`experiment/experiment_results/dense-egr/review-supplement-20261022/`。指标文件`offline-metrics.json`仅在运行全部success/closed后生成。EM/F1、E-R/FCR、Initial/Final K、Recall@1/2/5/10、MRR/nDCG、逻辑与实际新增调用/token、资源响应token、耗时、覆盖与N/A原因齐备。smoke-1不生成推断性CI。

`score_review_supplement.py compare-existing --baseline ITEMS --candidate ITEMS --name NAME --validity TEXT`可离线计算相同ID预测的EM/F1、胜平负、10000次seed42 bootstrap；输入目录前后hash核对，发现后台修改就失败。只支持本轮HotpotQA Gold，不允许把其他库误套HotpotQA。ID配对不等于等预算，必须显式填写比较边界。主表最强竞争基线按预先固定的均值选定，不能逐题挑选胜者。

## 晋级规则
本轮用户仅授权smoke-1；成功后停止，等待后续明确指令。后续smoke-100固定前100题；完成审核并获批准后才能扩展full。新增full入口需验证并物理复制100题结果，不能使用覆盖旧目录或跳过审核的快捷方式。所有新补充结果在正式评测前均不能回填论文结果表。
