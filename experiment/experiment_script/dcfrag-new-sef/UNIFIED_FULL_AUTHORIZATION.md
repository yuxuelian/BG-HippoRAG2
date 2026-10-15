# 统一口径全量补齐队列

rollback_baseline: 9d0404dd7c19aa297f21d1e33e4753c2c229fb7f

用户授权：『全部需要统计口径 需要新增实验 执行QA我全部运行 直接执行full 目的是以最快速度 得到全部统一口径的数据』。human_authorized_gate_skip1/10/100；明确扩大到内部表格缺失基线及DCD参数QA重放。不是改变DCD算法或根据test调正式阈值。

## 范围与预算

1. Native Top5/10/DCD-All三个数据集各1000：9000条件，补表2/4/5/8。
2. Native20三个数据集各1000：3000条件，仅统一新tau0复用入口；完全同payload先Dense再Random确定顺序，不选答案好坏，实际新调用通常0。
3. 表6六种DCD窗口/配额各2Wiki1000：6000条件，只读旧冻结候选重新QA，不读取旧答案作结果、不重建索引/不检索。表3可从候选离线重算，不能用新SEF答案替代候选指标。
4. MuSiQue低阈值Dense[.001,.0003,.0001]、Random[.1,.03,.01]，各full1000；按降序找到首个相对F1下降<2%的非零点即停止该模型，最多6000条件。若无符合点明确无观测折中点，不能把极限充当折中。

总计划上限24000条件（含3000完全可复用Native20）；初次新QA调用上限24000，实际扣相同输入成功复用。已知length+Answer+预算耗尽条件允许一次格式恢复，最多再24000调用，除此不自动重试。模型只127.0.0.1:9999/v1 Qwen3.5-9B-AWQ-4bit/temperature0/max2000/thinkingfalse两个旗标，5workers，数据集串行，不重复加载索引/模型，不修改冻结源。使用现有ModernBERT缓存分数，无新SEF模型加载/调用。

48 worker来自45单次格式恢复和完整ownership/hash核验流程。新实验owner experiment/experiment_results/unified-qa-full-01，逐题success唯一恢复authority，原请求/恢复分别记账。index/runtime/候选/文本/config/hash冻结；runtime canonical只有id/question/contexts。使用历史候选快照不是使用历史full答案；答案只可复用新sef-test-sensitivity-01/sef-followup-full-01/sef-threshold-boundary-01和本owner的相同完整payload成功结果，验证contract指纹和index/generation，不按结果挑选。

## 统计口径

输入规模统一取最终成功QA响应prompt_tokens；格式恢复额外请求费用另计，禁止把失败/恢复累计token当最终输入大小。旧45 summary tokens_success曾累计原+恢复，应以其逐题raw_response/format_recovery重算，不照抄旧aggregate作输入token。

50离线脚本计算新Top5 vs 已有新DCF-Dense：1000共同ID；paired bootstrap10000次/seed42；双侧Wilcoxon及exact McNemar，三集同指标Holm。DCD输入压缩按新DCD-All与新DCF逐题usage计算。Gold只QA完整后离线读。所有新summary逐arm登记项目metrics register；统一派生JSON保存在owner。

## 排除与剩余审计

CatRAG/PropRAG保持原独立效果对照、不属于统一内部批次；训练表为新ModernBERT validation选择，不需QA。本队列不自动改正文或论文表格，完成后先审计再表格回填。表3来源分解仍须从冻结分支keys离线核查。

任何请求/身份/协议错误停止并保存成功items；不因质量下降停止本描述性full。cheap preflight无API调用已核验Native5/DCDvariant1000题source/index/corpus文本，QA模型在线，静态编译通过。正式Dense.009/Random.2固定。选择状态hold（结果待审计，不自动宣称提升）。
