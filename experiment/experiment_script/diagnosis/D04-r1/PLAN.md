# D04-r1规划器接线修复
rollback7dc69ee；旧D04真实30题全plan_abstain，无binding/verifier/QA。证据隔离规划器误把“无证据”当放弃理由，不算机制通过。
r1仅修问题compiler提示，明确不回答事实、不判断可解性，普通多跳必须输出slots；只显式比较或不可理解才abstain。增加两个独立虚构问题live compiler预检（2新loopback调用），通过后同canonical首1/10重启。binding/verifier/原位置交换/QA合同不变，不按gold修规则。
源D04-r1/结果D04-r1，旧D04保留；7单测+synthetic plan验证；默认workers5，三集串行，100/full门禁不变。
预算原3集100每题最多8次本地调用，额外2次synthetic compiler；不加载模型/向量、不新检索或改论文。初始hold。
- [in_progress] compiler修复/source freeze/独立live预检
- [pending] canonical1/10；通过条件100
- [pending] 逐题拒绝/接受/交换/质量审计
