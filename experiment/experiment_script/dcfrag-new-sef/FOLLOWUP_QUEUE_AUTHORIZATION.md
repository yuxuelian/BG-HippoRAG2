# 敏感性后自动衔接15000QA

用户明确要求『请将这15000个QA也加入队列 当前24000条件完成后自动执行』。baseline89eb9b8，范围按EXPERIMENT_LEDGER M03/M04/C01/C02/C03三个数据集各1000，共15组15000条件，直接full跳过1/10/100，无需逐组再确认。

独立后续队列46等待sef-test-sensitivity-01/full-status=all_full_complete_awaiting_audit，再核对6组24个条件各1000成功item和所有原/恢复请求闭合。当前队列不修改、不停止、不与其并发生成。前置失败则后续标blocked，不继续烧调用。

顺序每数据集：fixedDCD+Dense.009、fixedDCD+Random.2、Native@xN、Native@xD、fixedDCDprefix@xD。使用新模型连续score/正式tau，候选从原native20/dcd-all封存快照只读，无DCD检索/窗口/结构重跑，原索引/corpus不动。服务独立CUDA1/max2048/batch4/100ms；两模型串行，不重复加载。

45每题成功JSON为恢复authority，contract包含所有模型/候选/文本/预算/输入依赖hash；只复用相同payload且generation/index匹配的同问题成功响应。原回答不等于相同输入，不按答案正确性选。全部输出experiment/experiment_results/sef-followup-full-01，no QA labels at runtime。已知输出cap允许一次结构格式恢复并保留费用/原响应，不无限重试。遇协议错误停止。

预算最多15000QA初次请求+严格eligibility的一次格式恢复上限15000，实际可因相同请求去重减少；分类只M03/M04，各池每query<=20条，上限120000pair请求（实际由固定池计数更小）；无外部API。C只截取冻结排序不推理SEF，三集串行。不会生成时延主张或自动改论文。

生成后输出summary-1000.json、items/scores/requests/recovery-requests并登记项目metrics；A组离线公平统计/hop/压缩/论文同步不由本队列假装已完成。formal参数来源selected_sef_models.yaml固定，Random.2不读classifier原.569覆盖。
