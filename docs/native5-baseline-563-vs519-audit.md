# Native5 baseline历史56.3与当前51.9差异审计

用户指出的历史确实存在：unified-qa-full-01/hotpotqa/native-top5/summary-1000.json EM=.563，不是旧DSRR。此前仅定位到old-dsrr56.3是不充分的。

## 逐题对账

两组同HotpotQA1000问题，初始5段落ID及顺序1000/1000完全相同；不是检索/TopK变化。重新按同QAExactMatch对Gold评分：历史563题、当前519题；历史对当前错77题、历史错当前对33题，净-44题=-4.4pp。答案原文676/1000相同。历史无Unknown，当前125Unknown；77个历史正确回退中26个变Unknown，51个变其他答案。不是全部因拒答。

前100历史63%→当前58%；后900历史55.56%→51.22%。下降两部分都存在，非前100复制混乱造成。

## 契约差异

历史generation:Qwen3.5-9B-AWQ-4bit/temp0/max2000/thinking false（两个形式），system要求只返回Answer:简短答案；user为Wikipedia Title+段落原文+Question/Answer。无需引用、无需判断Answerable。

当前同模型名/temp/max/thinking，但单user消息，重复三行规范，JSON context_all/原问题/current_question/completed_qa包装，要求Answer/Answerable/Evidence和p1等引用，并明确证据不足Unknown、最小答案。是“带拒答/引用合同的直接QA”，不是历史plain QA的等价复现。回答任务、输入长度及role都改变。

历史平均prompt791.246tokens，当前需从summary统计，不能把模型同名当所有运行环境一致。历史响应fingerprint含vllm-0.31.0-748e8fd7，当前后端revision/量化serving批次未建立相同证明，不能排除服务漂移。

## 原因判断

确定：初始检索相同、评分相同、提示词/输出契约不同。26题Unknown可直接观察到拒答路径对EM的损失，51题内容/粒度变化可能由包装/约束/服务差异共同影响，不能未经控制变量实验精确归因比例。

样例：Terry Gilliam→Unknown、Alemannic→Unknown；Jackson→Jackson County、Omega SA→Omega、KFC全称→简写；N.Scott Momaday→Ellen Glasgow、Boise→Dallas是真实内容差，不只是格式。

## 对当前full报告的影响

51.9%不能标为“复现历史原生56.3%的baseline”。它是当前line-contract direct baseline；JCR58.1对它+6.2pp，算术有效但不能直接声称对历史plain Native5也+6.2。历史plain56.3对JCR58.1为+1.8pp，仅不同合同历史参考，未验同后端条件不能直接当正式配对因果增益。

应保留当前实验结果，在主报告中区分plain Native5 vs constrained direct；如做严格复现，冻结plain prompt+role+context格式并在同服务运行，与当前line direct/JCR三arm控制比较，不能事后改baseline标签或覆盖旧数据。若用户要求新user-only prompt，则属于另一新合同，不能声称精确恢复历史system prompt。

本轮只离线审计，无新模型调用，正在进行的语义评分不动；不按答案长度/Gold裁剪答案。机器产物：jcr-r8-native5-full-20261018-v1/full/baseline-history-audit.json，包含1000对原答案/新答案/EM/context一致性。报告不冒充提示词因果消融。
