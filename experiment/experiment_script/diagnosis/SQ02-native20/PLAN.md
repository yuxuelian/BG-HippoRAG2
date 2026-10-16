# SQ02-native20独立上下文对照
rollback2cbc562；固定SQ01-r1 plan/step提示、模型/累计历史/最终原题策略，仅将context替换为Native/PPR Top20（无DCD/Dense rerank/保护/SEF）。基线是unified-qa-full-01/<dataset>/native-top20原单次QA，不是DCF baseline。
同canonical三集1→10→100；全部20段原文原序每步给模型。SQ01-r1的question-only plan若完整请求payload精确匹配则复用，保证同子问题计划且0新plan调用；不复用其step答案。缺少plan才新生成并计数。无answer/evidence gold进入runtime，评分在全部生成后。Native20的contract/20唯一keys/runtime/index/原payload与文本hash全部核验。
Qwen3.5-9B-AWQ-4bit loopback9999/temp0/thinking双false，plan1000/step1000；最多plan1+steps5。初100每集现有100个plans可全复用，三集最多1500新step calls，0–300新plan（仅缺失时），无外部API/自动重试，无新检索/索引/模型权重加载。workers5、数据集串行，单份文本共享。
10题F1下降>2pp或EM>5pp hold并逐题诊断，不扩100；全部fallback则hold_no_activation；通过自动100。全量需新授权，不继承其他方案。current selection hold待诊断，原SQ01-r1保留比较，未改论文。
- [complete] 实现/7单测/冻结d0cf028/预检
- [complete] canonical三集1/10通过并完成各100
- [complete] Native20单次vs逐步配对、同plan跨context变化/成本REPORT.md及audit.json

Native20逐步100题Hotpot66/78.5467，2Wiki61/67.0881，MuSiQue27/39.0646；相对Native单次F1-.844/+4.333/+3.273pp，CI均跨0。相对DCF逐步前两者2Wiki/MuSiQue绝对分数更低；完成65/50/27，回退35/50/73。749step/0plan新请求，3828113tokens、300计划精确复用；0HTTP失败。保持当前实验hold，不full不改论文。
