# 真实pipeline成本与SEF初始状态验收

冻结291b305，使用v3full冻结common和modules；workers8，HotpotQA固定前1/10题，组间顺序，单dataset共享index，fresh输出/cache，无候选重放。原质量full未改动。新增44QA，另有真实图检索fact识别等调用；不是总LLM调用仅44的完整成本声称。

## 实测

| 条件 | 1题wall(s) | 10题wall(s) | 10题EM | 10题F1 |
|---|---:|---:|---:|---:|
|Native20|21.11|28.14|.6|.786667|
|Native20+SEF|24.65|32.57|.5|.686667|
|DCD-All|19.69|33.49|.6|.786667|
|DCD+SEF|20.68|27.78|.4|.653333|

均完整1/1或10/10，failed0，qa cache hit0。wall含Python启动/index加载，各组独立检索，不能从小样本顺序运行中宣称统计稳定的加速。SEF状态as-is，初始加载状态随阶段/时间变化，不是严格全warm或全cold公平比较。

smoke10出现答案下降，停止自动扩大100/full。变化题/候选顺序/SEF评分和证据评分已保存quality-diagnosis.json；本次两个配对的实际候选均相等，但这种独立检索runner并不提供长期严格快照保证。无配置修补、无测试Gold调参。

## 初始加载诊断

独立新启动服务，第一次status.loaded=false。相同合成XML输入依次请求：首HTTP4.2971s、随后warm HTTP0.1086s。无QA，2次SEF评分。首请求包括lazy load/排队/推理/HTTP，不能称纯加载4.2971s；合成单对非真实1000题分布，指标不用于答案质量。测试时共享物理GPU上已有QA服务，非独占GPU。完成后shutdown本次所属12003服务。

来源：
- experiment/sef-budget-controls/results/sef-initial-state-v1/summary.json
- experiment/experiment_results/dcfrag-end-to-end-2026-02-08/results/pipeline-cost-acceptance-v1/smoke-1/benchmark.json
- 同根smoke-10/benchmark.json及quality-diagnosis.json

下一步可在独立成本目的的预先固定规模做重复测量，但需要明确接受已知质量下降和加载口径；当前不自动越过门控。HTTP warm100题性能已有独立结果。结果回填论文须保留wall范围、样本量及状态限制。
