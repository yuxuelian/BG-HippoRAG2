# D04逐槽位绑定实验台账

rollback1d17f12；初版freeze7dc69ee，修复版c4631fa。源diagnosis/D04与D04-r1，结果同名独立owner，不覆盖D01–D03。质量champion不变。
固定DCF最终集合/原文/QA提示模型Qwen3.5-9B-AWQ-4bit，loopback9999，thinking双false，plan1000/bind700（最多4）/verify600/QA2000（一次限定格式恢复）；零reranker/SEF/向量或权重加载。Gold生成后评分；canonical1/10/100，workers5，数据集串行。10题零交换hold_no_intervention，F1<-2pp/EM<-5pp hold；通过自动100，full另行授权。

机制：问题独立compiler定义slots/依赖/answer_slot，answer可以非最后槽；每槽只返回value与预编号原文unit_ids，字面grounding后独立verifier检查全部问题约束。按支持段落首次顺序原位置局部交换，其余位置不动；不向QA注入绑定或答案。
7项离线虚构fixture通过。初版30题全部plan_abstain，compiler把无证据理解成不可回答，未进入绑定；保留原D04。r1明确普通多跳应只编译而非判断可解性，加入独立虚构示例；2个虚构online问题通过才重启同prefix。

## r1结果

| 数据集 | n | 原EM/F1 | D04 EM/F1 | 接受/交换 | 结果 |
|---|---:|---|---|---|---|
| Hotpot | 100 | 66/79.6467 | 65/79.3134 | 35/9 | 未触发质量门槛但无收益，hold |
| 2Wiki | 10 | 80/80 | 80/80 | 3/0 | hold_no_intervention，不100 |
| MuSiQue | 10 | 50/54 | 50/54 | 2/0 | hold_no_intervention，不100 |

ER/FCR和段落集合不变；非path段落原位置核验通过。Hotpot9题交换、8新QA，一条exact payload历史复用；唯一答案变化Kyle York/Dyn收购问题Oracle Corporation→Oracle，EM1→0/F1 1→.6667。未更改gold别名或parser，不称语义推理退化已证实。
Hotpot拒绝：binding_abstain33/value_not_grounded15/verifier9/missing_answer_slot7/重复支持1。planner有“只输出s1/s2但answer_slot=s3”的不一致，不擅自把最后槽作为答案（因为answer非末槽是设计要求）。2Wiki/musique各2/1此类拒绝。binding多次引用宽泛同组段落，使支持排序未必是真依赖顺序，仍需人工审计。

r1实际已完成阶段调用120plan+235bind+50verify+8QA，0恢复/HTTP失败，总1,124,583 token（prompt1,096,899、completion27,684），112条最终QA精确payload复用，不等于线上部署免费。synthetic预检2次另计；初版30plan另计，不混作r1质量结果。
报告D04-r1/REPORT.md，逐题上下文/plan/bindings在paired-audit及audit.json；source audit_slots.py。本轮不晋升、不full、不修改论文。

下一工作需先在独立开发集检查compiler slot引用一致性、binding是否最小必要支持及有真实逆序的覆盖，而非继续按测试题改长提示。当前方法虽能激活，仍没有质量/成本证据支持采用。
