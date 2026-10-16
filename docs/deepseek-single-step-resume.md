# DP02单子问题授权修复与恢复

用户明确“可以1-4个，请修复然后恢复，已经执行过的不要再执行”。rollback d25a693，freeze83ea568。core仅分解数量2–4→1–4（提示/schema/校验）改变；Qwen问答、seed、检索/预算不变。23相关无模型测试通过。
原54 Hotpot success+两集各10 success指纹/contract保留。新resume100脚本严格限定source差异是数量修改，原结果字段不变；旧DeepSeek请求只允许同prompt数量2→1/schema minItems2→1差异时复用已响应计划，不重发；Qwen完整payload相等也复用，未知started请求仍停止不自动重试。执行来源另记single-step-resume-execution.json，不重写旧contract。新请求规划按1–4，原已完成2–4 plans继续有效。
预算仍原smoke100总270新外部calls，失败前45已用、余额225，不额外批准/发调用；全owner预算锁计数包含已发。用户限定恢复canonical前100，仍三集串行workers5，无full。
原失败ID5ae1ee6d5542997283cd22fd已复用单子问题计划，成功回答Headless Body in Topless Bar，不新增该题planner请求。恢复时新批次开始的另外ID正常计费，成功题不重做。运行DP02/logs/resume100-controller.log，结果各summary-100.json完成后生成。旧失败日志保留，不把之前中断伪称通过。
