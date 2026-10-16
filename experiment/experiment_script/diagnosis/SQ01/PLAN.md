# SQ01 独立逐步问答实验

rollback:627102756feea9ab9f621ae56254647cb3fde01e；用户明确要求删除此前hold/reject方案，不归档运行产物。删除仅限本轮diagnosis旧D01–D04-r1/根脚本及专属台账；原DCF baseline/SEF/DCD/共享语料索引/论文和无关工作树不动，Git旧提交保留回滚，不清历史。

## 单一假设
固定DCF最终全部context、原顺序、QA服务。先仅根据原问题生成2–4个简短子问题，再将原问题追加为最后一个求解步骤。每一步发送完整context+全部历史(question,answer,evidence_ids)+当前子问题；最终一步回答原问题，直接使用其短答案，不追加润色。比较题允许两个属性子问题和最终比较，不需要路径线性化；子问题用历史实体值，不重新检索、不排序。

plan仅问题，不给上下文或答案；2–4问题，不得生成事实答案，重复原问题不作为子问题。max_tokens1000。每个step max_tokens1000，结构化answerable/answer/evidence_ids，非thinking双false。引用ID存在只是最低协议检查，不保证蕴含；保留全部原文和历史供审计。每步明确历史是待核验结果而非真值，可以依据上下文纠正；不得输出思维链。
step answerable=false即停止并复用原DCF答案，报告fallback，不伪称机制成功。空答案/无引用/未知引用作为semantic step failure回退；HTTP错误、截断、结构协议错误停止，保留响应，不自动重试。不能按gold挑答案。

## 比较与复现
唯一新增条件sequential_qa vs冻结DCF原单次QA。源baseline sef-protected-comparison-full-01/<dataset>/dcd-dense-sef；逐条contract/model/runtime/index/文本/原payload核验。运行只投影id/question，gold只全部生成后离线评价。
Qwen3.5-9B-AWQ-4bit/127.0.0.1:9999/v1/temp0，thinking两旗标false；不更换量化或服务配置。QA证据集合/顺序/文本完全不变，不注入额外检索材料。不同生成提示/结构化解析是该策略的一部分，不能声称只隔离了分解本身；未来如有正信号再补plan-only控制。
canonical三集首1→10→100，dataset进程串行workers5，文本only读封存parquet，不加载向量/图/权重。每题max1 plan+5 steps=6请求，3集100最大1800本地调用，10题累计最多180；success item与每步请求持久化，恢复从首ID检查，不重复已完成请求。full需新授权。
门禁10题F1<-2pp/EM<-5pp hold并逐题错误传播审计；实际完成推理为0则hold_no_activation，不扩100。1题只协议不判质量。通过自动100。EM/F1/Recall1,2,5/coverage/full5/ER/FCR/完整链EM、fallback/步骤数/calls/tokens/耗时/并发/Gold隔离与changed per-item context全记录。当前测试已暴露，定位探索验证，不当新无偏泛化证据。

## 阶段
- [in_progress] 删除旧诊断方案，独立实现与开发单测/冻结
- [pending] canonical1/10；通过条件100
- [pending] 逐题中间答案/错误传播/成本审计与selection决定
