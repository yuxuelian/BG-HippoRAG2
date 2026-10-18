# 原生HippoRAG2 QA隔离验证：执行完成但兼容性失败

上游d5c8329422e0a0b834a15874545cb6a74b4f9b26源码快照，import路径/home/kaibo/DCF-RAG/baseline/hipporag-upstream-d5c8329/src；逐文件哈希与git archive核验前后不变。未使用JCR/SequentialRescue。只调用原HippoRAG.qa，Native5冻结输入与JCR相同，未重跑PPR，不能称端到端原生复现。

环境：默认Python torch/NCCL ncclCommResume导入失败，无调用；改既有hippo-rag环境torch2.5.1成功，不安装依赖或改上游源码。

固定1→100完成；100/100items，原生QAExactMatch评分0/100；finish_reason stop72/length28，总token312172。此零分是上游解析/当前服务兼容性故障，不可归为全部模型答错。

原生qa使用response_content.split('Answer:')[1].strip()，选择第一次出现的Answer:。当前模型经常输出Thinking Process，在解释输出格式时即出现引号内Answer:，最终才输出真正Answer。首题最终2004 Paris Motor Show正确，却解析为格式说明片段开头、长度993的文字。

原生prompt内Thought和few-shot保留不变；原生client没有项目的双thinking=false控制。因此模型推理/服务默认与当前JCR不等价，不能用此零分声称JCR巨大收益，也不能偷偷改split为最后一次、加短答案prompt后称原生。后台任务exit0仅执行完成，不代表质量/协议验收通过。

状态：hold，停止扩大full。需与用户确认可否仅设置模型服务的非thinking配置（不改原生代码/prompt）；若完全不允许服务配置调整，保留原生0分作为兼容性失败记录而非正式有效baseline。历史56.3属于另一plain短答案合同，不等于原生prompt。

产物experiment/experiment_results/upstream-native5-d5c8329-v1/smoke-100/；原响应完整保存可审查。本轮不发新裁判，避免给明显解析异常输出花评估token。
