# SQ01-r1简短答案协议修复
rollback dd96a38；SQ01首轮三集10题下降，原始结果暂留供本轮协议审计，不继续100。
变化仅step prompt明确answer是最小目标值，不复述主体/关系/解释；who/where/when/how many/yes-no给类型格式示例（通用，不用gold），明确character/actor/film等目标槽位。模型/上下文全量/历史/plan/步骤/分数/输出budget均不变。不是后处理从长答案挑gold，真实重新生成；新版本同canonical首题重新门禁。
step变量格式修复将新提示hash纳入source contract，不复用旧SQ01 step预测作r1。仍plan max1000，step max1000，最多1+5=6请求/题，三集100最多1800本地调用，workers5串行数据集。固定原DCF reference，fallback只无充分支持/无效plan或step，明确计数。HTTP/截断/结构错误停止；Gold仅生成后评分。
1→10→100默认门禁不变，10题F1<-2pp/EM<-5pp hold，零完成hold；通过自动100。full需新授权。旧排序方案已按用户要求删除；SQ01原失败在本次新候选结束后按用户清理要求删除，协议问题仅保留简短说明。
- [complete] 修复/7单测/源码冻结e6d84fd
- [complete] 同prefix重启三集1/10，全部通过并完成各100
- [complete] 逐题历史/上下文/计数、配对区间和成本审计；未full

当前仅SQ01-r1保留；原首轮SQ01退化已按用户要求删除，旧D01–D04-r1亦已删除。
100题：Hotpot65/79.5039 vs原66/79.6467；2Wiki63/71.1238 vs原62/68.6308；MuSiQue28/40.0656 vs原27/38.2813。逐步完成71/58/29，fallback29/42/71。所有证据集合/顺序不变，1072新调用、2222397tokens，0HTTP失败。CI跨0，不宣称提升已证实，保持当前实验hold待full授权；REPORT.md和PAIRED_STATISTICS.md见输出目录。
