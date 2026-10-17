# DSRR行协议固定前缀验证

2026-10-17；source53767bb；模型Qwen3.5-9B-AWQ-4bit，loopback9999，thinking false，output2000，input8000，window12288。全部离线Array复用，DeepSeek新增0，无在线检索、无索引加载。

原v1 smoke1失败：链第二步抄错32位passage hash。raw保留line-protocol-comparison-v1；不可标passed。修复为请求内p1/p2短标签，内部严格映射真实ID；未知标签不接受。新v2回到同canonical第1题验证成功，再扩到固定前10，首题成功缓存复用。

|arm|成功/请求|EM|F1|逻辑调用|prompt tokens|completion tokens|
|---|---:|---:|---:|---:|---:|---:|
|short_direct|10/10|30%|49.5063%|10|44349|191|
|lines_direct|10/10|60%|75.6667%|10|39513|173|
|lines_chain|10/10|50%|65.6667%|34|143416|652|

共54逻辑生成请求（smoke1计入前10复用，非另算），实际相同payload由request cache复用，tokenizer调用额外，不宣称end-to-end成本。输出解析失败0、fallback0、duplicates0、missing0。所有arm相同20篇段落正文/顺序；lines使用短ID，因此metadata/token数非完全相同，short prompt不同，不能将全部差额归为行序列化本身。

共同Recall1/2/5=45/70/85%，coverage5=85%，full5=70%，完整context FCR90%，平均context字符14090.3。ER本轮未单列summary，不能以FCR替代。runtime Gold none，评估只在全部生成后读取Gold。

关键逐题：
- 5ae1b2b9554299422ee99684 lines_direct National Archives and Records Administration；chain先识别该机构，再在问题要求其视为职位/任命人的不合理分解下生成James Farley，最终错误。链不应把所有已生成步骤当必须满足的事实。
- 5a75f0ea5542994ccc91866c lines_direct A41；chain从两条道路集合开始，后续未正确收窄，最终A41/A5117。这是集合筛选/答案目标丢失，不是缺段落。
- short_direct多个题仍给一句解释（40词以内），固定前缀评分下降。行字段输出在此样本更简洁，但小样本不能外推全量。

结论：协议可执行性修复通过；chain相对lines_direct EM/F1均-10pp，质量门禁hold_quality_regression，不自动扩100/full，不恢复12000队列。30模型free测试通过。下一步优先单独修最终目标整合/分解不合理前提处理，而非提高检索轮数；预算安全fallback为独立确定缺陷，可先单测实施，在线使用独立候选再回同前缀。

结果：experiment/experiment_results/ablation/ABL02-dsrr-only/line-protocol-comparison-v2/summary-1.json及summary-10.json；逐题item、events、request raw保留。
