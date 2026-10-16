# D04-r1规划器接线修复
rollback7dc69ee；旧D04真实30题全plan_abstain，无binding/verifier/QA。证据隔离规划器误把“无证据”当放弃理由，不算机制通过。
r1仅修问题compiler提示，明确不回答事实、不判断可解性，普通多跳必须输出slots；只显式比较或不可理解才abstain。增加两个独立虚构问题live compiler预检（2新loopback调用），通过后同canonical首1/10重启。binding/verifier/原位置交换/QA合同不变，不按gold修规则。
源D04-r1/结果D04-r1，旧D04保留；7单测+synthetic plan验证；默认workers5，三集串行，100/full门禁不变。
预算原3集100每题最多8次本地调用，额外2次synthetic compiler；不加载模型/向量、不新检索或改论文。初始hold。
- [complete] compiler修复/source freeze c4631fa/2个独立live预检通过
- [complete] canonical1/10；Hotpot通过并完成100，另两集零交换停10
- [complete] 逐题拒绝/接受/交换/质量审计，D04-r1/REPORT.md与audit.json

Hotpot100接受35/交换9，EM65/F1 79.3134 vs原66/79.6467；唯一答案变化Oracle Corporation→Oracle。2Wiki10接受3/交换0、MuSiQue10接受2/交换0，指标不变。保持hold，不full不改论文。r1完成120plan+235bind+50verify+8QA，1124583 token；synthetic2调用另计，无HTTP失败。planner部分answer_slot未实际定义而拒绝，不强制改为最后槽。
