# D04逐槽位句子ID绑定
rollback1d17f12；旧D03/D03-r1不覆盖，quality champion不变。
单假设：将整条路径生成拆为问题计划与逐槽位绑定，用编号原文片段避免引文复制/方向错误。问题计划只看问题，1–4个顺序槽位，每槽有依赖与查询表达，answer_slot可非末槽，其他槽用于约束；比较/多分支仍abstain。每槽根据先前绑定与固定原文句子ID返回唯一值及支持ID，缺失/歧义立即保留原序。不要求事实方向与查询一致。
所有value必须在被引用原文片段中（规范化词组）且ID有效；最终verifier审查全部约束、身份、引用、类型与唯一性，全部true才接受。仅引用原文grounding不等于语义正确；保留审计。
接受后按槽位支持段落首次出现顺序，仅交换这些段落原位置；非路径位置不动。无接受或无需交换时精确复用原QA。不向最终QA注入slot value/解释，不改段落集合/原文/提示。
资源：Qwen3.5-9B-AWQ-4bit loopback9999；plan max1000+最多4 bind各max700+verify max600+QA max2000+最多一次受限恢复；每题上限8调用，三集100上限2400，本地无外部API/网络重试，零reranker/SEF/模型权重加载。workers5，单数据集进程串行，只读parquet hash/content。
canonical1→10→100；10题F1<-2pp/EM<-5pp hold；零交换hold_no_intervention；通过自动100，full需新授权。test已经暴露，只作探索验证，不包装新泛化结果。
- [complete] 实现、7项独立虚构fixture测试、源码冻结7dc69ee
- [complete] canonical三集1/10，30题全plan_abstain，后续未运行
- [complete] 判定compiler误把无证据当不可解，保留D04；独立新D04-r1修复，见其PLAN/REPORT

旧D04零绑定/核验/QA，不能称机制通过；未扩大100。
