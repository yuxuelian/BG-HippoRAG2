# 分解user模板few-shot与代词依赖

用户要求system仅一句、user使用变量占位+few-shot、第二个起依赖前序未知答案用代词。Rollback5505e56，baseline-before-decompose-user-fewshot-20261017。

实现src/hipporag/decomposition_prompt.py，版本user-fewshot-pronouns-v1；SYSTEM_PROMPT一句；USER_PROMPT_TEMPLATE含{question}，JSON编码问题，只替换占位避免示例JSON花括号冲突。4个手工虚构few-shot覆盖2-hop、3-hop、比较独立分支、集合与日期过滤。依赖使用that person/city/work/date/those films+from subquestion N，不猜未知答案；独立第二分支保留原题实体，不能机械代词化。原题最终由Qwen回答，分解不重复原题。

DSRR plan请求使用模板；其余QA/route/resolve仍Qwen。QuestionPlanner接受精确question-only模板（防任意上下文/历史字段），json_object传输schema追加user，不追加system。旧SequentialRescue question-only JSON路径保持兼容。模板适用于DSRR实验路径；旧SequentialRescue未迁移成此few-shot模板。

36项DSRR/QuestionPlanner/qa_rescue/network isolation测试通过（无真实新增外部调用）。selection hold，仅按用户要求变更，不宣称质量改善。

为避免活进程读到一半新源码/混合旧计划，已停止自有队列。暂停时Hotpot C001584成功；外部账本584预留583responded+1started，总3000批准限额剩2416。全新分解模板不兼容旧plan缓存；新三集3000题全部使用此模板最多需3000次新调用（较剩余额度缺584），不可隐式刷新/删除账本或对旧题重复计费。旧结果只读保留，不将其称为新模板结果。恢复新模板full前需明确预算/复用口径，当前paused_for_decomposition_prompt_revision。
