# DSRR02-r1矛盾拒答协议修复
rollback f5756db。用户同意修复再验证。唯一算法差异：answerable=false时丢弃非空answer，原始response事件保留，并发出contradictory_abstention；不能将no当成功答案/进历史；原引用校验/失败类型/检索/路由/模型/预算不变。
旧DSRR02完整success H39/W10/M10核查无此矛盾，可复制到新owner保留原fingerprint来源并换新contract指纹，响应内容不变。旧未完成题完整payload相同且responded请求/成功retrieval可复用，不重发；不确定started仍停止人工审计。新source逐字证明只有此补丁，不能复用受影响旧成功。原输出不覆盖。
canonical1/10门禁由兼容success重算；Hotpot同prefix继续100，2Wiki/MuSiQue旧DP02仅10完整，仍只到10（缺新DeepSeek预算不扩大）。25+新增矛盾拒答测试后冻结。新本地生成实际calls与继承success分开，零新DeepSeek。整体DSRR收益不拆补丁，不改论文/full/champion。
- [complete] 26项相关测试/source freeze85bbc48/旧success无矛盾核验复用
- [complete] 同prefix1/10→Hotpot100完成，另两集10，零新外部调用
- [complete] 整体off/on/旧版审计：Hotpot off60/72.5738 vs on59/71.2738，旧DP02 64/76.6488；未进一步收益，不晋升。2Wiki10 on90/90，MuSiQue10 on20/27.5，不外推。

矛盾拒答已归一化1次并越过原中断点；新Hotpot仅search2，recheck21/stop11，fallback23。当前整体版本较旧退化，保持hold不替换、不full不改论文。详见docs/dsrr02-r1-validation.md。
