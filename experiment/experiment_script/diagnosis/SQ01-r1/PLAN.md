# SQ01-r1简短答案协议修复
rollback dd96a38；SQ01首轮三集10题下降，原始结果暂留供本轮协议审计，不继续100。
变化仅step prompt明确answer是最小目标值，不复述主体/关系/解释；who/where/when/how many/yes-no给类型格式示例（通用，不用gold），明确character/actor/film等目标槽位。模型/上下文全量/历史/plan/步骤/分数/输出budget均不变。不是后处理从长答案挑gold，真实重新生成；新版本同canonical首题重新门禁。
step变量格式修复将新提示hash纳入source contract，不复用旧SQ01 step预测作r1。仍plan max1000，step max1000，最多1+5=6请求/题，三集100最多1800本地调用，workers5串行数据集。固定原DCF reference，fallback只无充分支持/无效plan或step，明确计数。HTTP/截断/结构错误停止；Gold仅生成后评分。
1→10→100默认门禁不变，10题F1<-2pp/EM<-5pp hold，零完成hold；通过自动100。full需新授权。旧排序方案已按用户要求删除；SQ01原失败在本次新候选结束后按用户清理要求删除，协议问题仅保留简短说明。
- [in_progress] 修复/单测/源码冻结
- [pending] 同prefix重启三集1/10，通过条件100
- [pending] 逐题错误传播和真实调用成本审计
