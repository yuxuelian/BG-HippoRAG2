# 最小答案约束下三路DSRR比较

授权：用户要求恢复一致最小答案约束，并比较直接QA/强制DSRR/direct-first DSRR。rollback04e749a。新提示词启动新smoke1→100；无新full授权，不直接1000。HotpotQA固定canonical prefix，三arm串行workers10，一个只读索引。

C000 direct_only；C001 direct_first；FORCED不运行direct probe，执行同一qa_rescue修复版分解链。三arm全部在真实模型system输入追加同一最小答案要求，只允许必要名字/地点/日期/数字/YesNo，不完整句、解释、重复问题；保留必要限定词/单位，40词原上限不变，不在输出后用Gold或字符串规则剪答案。子问题/整合/fallback也统一约束。FORCED是当前engine强制链，不冒充历史旧engine完全复现。

初始同Native20历史快照，分解现成，SEF/DCD关，无新外部分解。Qwen loopback9999/nonthinking/temp0/output2000/input8000/window12288/40calls，每步3检索。同配置新direct baseline一次建立，旧prompt baseline不混用。1+100共101题*81=8181逻辑QA/seed调用上界；补检索fact rerank另外最多2424，embedding/tokenizer另计。无HTTP自动重试，保存每题/请求并可恢复。

输出owner experiment/experiment_results/minimal-answer-three-way-dsrr-20261018-v1。源码复制入owner执行，不改历史结果。依修订Gold政策允许加载完整记录，但仅问题/段落/分解输入运行，Gold不参与运行决策。统计EM/F1/证据/calls/tokens/触发/逐题差；质量下降先审计，不以test Gold调prompt。selection=hold，smoke100之后人工审批full。

## smoke100完成

每arm100/100，失败/重复0，peak10，初始上下文逐题相同。C000 EM60/F175.1452/calls100/tokens390855/FCR91%；C001 EM60/F176.4786/calls130/tokens520748/FCR93%；FORCED EM62/F176.8786/calls369/tokens1471279/FCR93%。初始Recall1/2/5=41/72/88.5%，full5=78%。补检索分别0/3/11轮，fallback0/1/5；direct answered94/94/0。成本含QA/seed，图fact/embedding不完整，不主张全端到端成本。

C001−C000 F1+1.3333pp，2/98/0，bootstrap10000 seed42 CI[0,+3.3333]pp；FORCED−C000 +1.7333pp，4/95/1，CI[-1.3333,+5]pp；FORCED−C001 +.4pp，2/97/1，CI[-2.2,+3.2]pp。唯一下降题5a8810485542997e5c09a590由1.6 million→1,600,000，同一数量不同写法；不改评分/答案后处理以抹平下降。配对结果与context IDs保存smoke-100/paired-audit.json。

相对旧弱最小化提示同prefix C000 47/64.34，本次60/75.15，说明输出约束变化有大影响；不据此将旧full40.6外推为新full数值。当前强制链相对条件链多约2.83倍token只高.4pp F1，CI跨零，不认定强制更优。

用户“允许”在100题报告之前，按门禁尚需报告后确认full，不启动full。selection=hold，报告完整结果请求确认，无Gold-based调参。

## 直接QA40道EM未命中诊断

离线逐题审计script audit_minimal_failures.py，产物smoke-100/direct-40-failure-audit.json。40题中34题官方完整证据在context IDs中，且证据全文确实进入实际请求；6题缺少官方支持段落，全部输出Unknown。不是只用全集合FCR代替实际prompt检查。

6题：5a71674f缺Retro Gamer，5ae1b2b缺Robert Digges Wimberly Connor，5a84807d缺Hugh Dancy，5ae3a1aa缺No Surprises，5ac25097缺George Russell，5a8249b8缺Jayalalithaa。后续两种链均未将这6题答成EM正确（两题有部分F1改善）；链也存在补检索后错误作答，不能把非Unknown当成功。

34题不能全部叫推理错误：大量别名/单位/标点/粒度引起EM=0，如Jerry Maren vs带本名日期gold、Theo Walcott vsTheo James Walcott、River Thames vsThames、13 vs13 seasons、1.6 million vs1.6 million passengers、Blue(DaBaDee) vsBlue。也存在真正比较/定位错误，如出生地东西比较、剧集先后、University Farm错成University of Missouri、目标Anderson Silva错成Chris Weidman。

Gold疑点：5ab997ad提问violinist noted for what，预测virtuoso...与L.Subramaniam证据一致，gold却Hindustani classical vocalist（岳母属性）；5ac5632e Yes/No问题gold=by明显异常；5a7c22bb题应before/after，gold却另一大学长描述，预测before也与1960/1890相反。5ab64cfa寿命比较含仍在世人物且无统一时间锚点，不贸然归纯算术失败。人工语义分类不改正式评分，需逐项复核，不能据34题完整证据就声称34题全是生成错误。
