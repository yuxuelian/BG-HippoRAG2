# 旧DSRR16失败修复

用户要求查看16失败原因并修复。Rollback0f68917 tag baseline-before-old-dsrr-failure-repair-20261017。原始记录均保留。
原因：6个Invalid supporting passage IDs全部为重复且上下文内的有效ID，零未知ID；5个Not concise（含同一题4arms）；2个answerable=false却answer=No；2个未完成本地QA/SEF request，1个未完成rescue，为此前暂停所留。
修复仅旧SequentialRescue输出规范化，不加入新版resolve/binding/failure_type/route/recheck：有效引用先验证全在context再去重；拒答标志权威，丢弃矛盾文本且事件留痕；过长答案整条拒绝、跳原题fallback，仍长则Unknown不裁剪不猜答案、不加入history。新增相关单测。
本地127.0.0.1未完成request/rescue各最多1次恢复重发，先保存uncertain-history；绝不重发外部请求（此实验本来不调用DeepSeek）。同qid跨arms缓存可复用。成功item跳过，失败补跑/summary重算，原trace/model raw留存，修复provenance单列。输出错误不影响队列。
旧contract保留，显式授权新qa_rescue engine hash，允许runner/SEF operational及本次输出validator源差异；预算/模型/检索/旧seed机制不改。selection hold，失败补齐不等于质量提升，不更新论文。
