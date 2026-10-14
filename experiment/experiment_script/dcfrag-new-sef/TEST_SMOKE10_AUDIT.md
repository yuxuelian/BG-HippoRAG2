# 共享Native20阈值敏感性smoke1/10审计

## 任务与冻结

用户要求仅描述敏感性，正式Dense.009/Random.2固定，不根据测试曲线换参。source00ce05e，rollback33f7b7e。实际入口43_test_threshold_sensitivity.py执行副本仅在experiment/experiment_results/sef-test-sensitivity-01/scripts，shared测试runtime和索引只读，原Native20候选池每题20条、source contract索引hash逐项匹配。

本轮Hotpot前1→10，两个模型顺序在CUDA1/batch4/max2048服务，同checkpoint训练1742步，QA9999/Qwen3.5-9B-AWQ-4bit/temperature0/max2000/two thinkingfalse。没有DCD检索、参数或结构实验，没有独立开发索引，未更新论文。

## 结果（每条件n10）

| 模型 | tau | EM% | F1% | context删除% | ER% | FCR% |
|---|---:|---:|---:|---:|---:|---:|
| Dense |0|60|75.6667|0|95|90|
| Dense |.003|60|78.6667|46|95|90|
| Dense |.009|50|65.6667|53.5|95|90|
| Dense |.03|60|78.6667|58.5|95|90|
| Random |0|60|75.6667|0|95|90|
| Random |.2|60|78.6667|27.5|95|90|
| Random |.569|50|68.6667|31.5|95|90|
| Random |.85|50|68.6667|32.5|95|90|

不根据这10题把Dense正式参数换.003/.03；Random保持用户固定.2。没有选最优/推广模型，质量回退不隐藏。

## 协议

score每模型各200候选对、scores成功10条；首题20对只打一次，后续10题追加180。QA条件80条，实际61次独立请求（Dense33、Random28，已逐条summary复核），另19条相同payload复用，相同输入成功payload跨阈值复用，未重试答案。所有score/QA identity/fingerprint校验，failed0/duplicate0，finalcontext保持源顺序。不将condition count等同calls；总61次包含首题门禁，未重复成功首题。

输出每模型summary-1/10及逐题score/items/requests；每summary登记项目metrics register。无最终3000题选择阈值，使用测试只作敏感性描述。样本分母只是Hotpot10，不称三数据集full完成。

## 回归诊断

见experiment/experiment_results/sef-test-sensitivity-01/smoke10-regression-audit.json。

题5a75f0ea5542994ccc91866c：
- tau0答案A41；Dense.009→None，删11个非gold上下文，gold missing保持0。
- Random.569/.85→A5117，删5段，gold missing保持0。
- Dense.003保留12段、.03保留8段都答A41，说明答案表现不随tau单调；无法从单例证明阈值因果，也不能一概说纯生成波动。

实际有质量回退，门禁selection=hold_for_quality_audit，未启动100/full。下一步若作者知悉该回退并明确允许继续描述性100题，可保持冻结参数/同prefix复用成功10题推进；不把此前成本实验接受波动泛化为所有新模型门禁自动豁免。时延仍非本论文目标，服务已关闭，不影响共享Qwen。
