# DSRR修复持续回归结果

2026-10-17；当前候选repair_mode opt-in，旧full继续暂停。当前stage为可靠性修复与诊断，不推广质量champion、不改论文。没有新增DeepSeek调用。

## 1. 实际完成的验证

- 模型无关测试58项全部通过：行协议/短引用、拒答解释丢弃、无效引用、截断、预算裁剪/最终调用预留、只读证据库、重复seed一次纠正/再次重复终止、阅读重试、离线数组、旧/新engine兼容、静态标记等。
- v6固定100跑到第64题发现明确拒答时Answer行含解释，解析失败；v6保留failed，不称passed。修复为Answerable:no权威，内部answer=None，原始解释保存在request，绝不当作答案。
- v7回归从同canonical第1题→前10→前100，复用完全相同payload响应，不重分解、不换样本。固定100全部完成，direct/chain各100/100、失败0。

|场景|n|EM|F1|逻辑LLM calls|实际检索轮数|
|---|---:|---:|---:|---:|---:|
|v7 fixed100 lines direct|100|59%|74.7873%|100|0|
|v7 fixed100 repaired chain|100|59%|74.7873%|333|0（对照禁用）|
|真实检索配置 fixed10|10|60%|75.6667%|34|0（自然未触发）|
|定向原失败5题|5|100%|100%|27|4（2题触发）|

关键解释：fixed100最终独立整合在无新检索时与direct输入相同，100题答案一致不能作为链收益。333vs100显示强制chain有明显额外开销，当前质量上不应推广。定向5题是缺陷回归，不是代表性质量评估，不能外推100%准确率。

## 2. 定向回归

- 5ae446175542995ad6573d1f：David Wells，原预算失败题，当前0轮检索答对。
- 5a7ef18c55429934daa2fc84：The Deer Hunter，原最终步骤超预算，当前正确。
- 5a75f0ea5542994ccc91866c：A41，修复集合列表污染，当前正确。
- 5a8393665542990548d0b1ea：No，真实3轮检索，覆盖duplicate_seed_detected/seed_repair，一次纠正后流程正常结束。
- 5a8790785542993e715abfac：Cheryl，真实1轮检索+read_retry，当前正确。

真实索引只加载Hotpot一个实例，结束释放，QA/seed/识别Qwen loopback，分解离线。定向读取只题目/Array，Gold仅事后评分。

## 3. 强制预算压力

另设4000输入token压力（标准8000不变），使用原Deer Hunter失败题保存的28篇累计上下文，真实tokenizer+真实Qwen。
3次context_fit，所有发送请求<=4000，累计28篇仍完整，输出The Deer Hunter。通过的是预算执行不变量，不把改变预算的压力样本当质量gate。
输出repair-budget-pressure/result.json。

## 4. 证据与资源审计

- 真实fixed10：累计ER95%、FCR90%；最终working ER95%、FCR90%；Recall1/2/5=45/70/85%，full5=70%。
- 定向5：累计与最终working ER/FCR均100%；Recall1/2/5=40/50/80%，full5=60%。
- v7固定100的最终工作集和累计证据分别重算于repair-audits/repair-regression-audit.json，不再仅报告累计覆盖。v7 unique logical generation payload329，其中207复用v6响应、122新HTTP，均responded；逻辑payload累计token1,258,964（含复用），不等于本轮新增token支出。历史timing含复用原耗时，不等于本轮墙钟。
- 无外部LLM/未加载新模型权重，tokenizer请求单列不混入生成请求。

## 5. DCD/SEF审计的处理结论

C001→C101：7题新增gold、4题丢gold（Native20换15+Dense5的配额替换）；C001→C011：16题丢gold全部确认为SEF删除；C101→C111：7题同样SEF删除。具体题和原输出保留component_evidence_changes。

这些是真实策略tradeoff，不是引用映射或score ID bug。没有基于测试Gold调配额/阈值，也不能靠不加验证强行称“修复”。正确工程处理是明确累计/工作集口径、保留被删候选和原始source、开发集再验证参数，当前策略保持冻结。

## 6. 分解静态审计复核

3000条均已扫描。人工复核发现：四步比较题普遍是必要的实体→属性关系，不应标冗余；正常that browser指代也不应误报。已移除“四步即冗余”标记并扩展指代词范围。验证型子问改为verification_needs_final_synthesis（整合提醒），不再称错误。

Hotpot前3个样例是双实体Yes/No筛选，保留Array、最终独立原题整合；2Wiki导演生日四步比较保留；MuSiQue复杂人物同名问题存在歧义但没有可证明的Gold-blind改写依据，保留待人工开发集处理。静态审计不修改成功分解、不用测试答案自动纠错。

## 7. 仍需明确的边界

- 技术缺陷已实现且经上述回归，但“每个题都正确”“所有策略都提高质量”不可能由这些回归保证。
- repaired chain fixed100没有净收益，仅可靠性恢复；不自动进行full。
- 选择性启用chain不是修一个bug而是新设计，当前数据提示应避免所有题无条件重复执行。需要事先注册路由规则并在新开发/验证数据验证，不能用当前Gold选择路由。
- 当前full runner未切换到候选：标准adapter通过rescue_repair_mode显式配置接线，默认False保留历史。只有用户批准新的实验配置才执行候选full。

## 输出路径

统一owner：experiment/experiment_results/ablation/ABL02-dsrr-only/
- line-protocol-repair-v7/summary-100.json
- repair-live-v1/summary-10.json、evidence-resource-audit.json
- repair-targeted-v1/summary-10.json（requested实际5，定向不是smoke10）及evidence-resource-audit.json
- repair-budget-pressure/result.json
- repair-audits/repair-regression-audit.json、plan-static-audit.json
