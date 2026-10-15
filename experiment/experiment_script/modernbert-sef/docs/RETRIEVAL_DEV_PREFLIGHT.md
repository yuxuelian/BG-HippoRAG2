# 真实检索开发验证准备与构建阻断

用户批准继续实验。基线3718fef，准备脚本冻结3c1a18e。没有运行纯DCD参数/消融，也未启动最终测试调阈值。

## 已完成

保持已注册100题开发集（34Hotpot/33 2Wiki/33MuSiQue）。先核验共享测试corpus：开发gold命中0/68、2/72、7/98，完整覆盖题数均0，不能直接使用其Native检索做dev阈值。

41_prepare_retrieval_dev.py按官方train记录提取每题全部contexts（包含原始干扰段落），不根据gold筛语料，去重后Hotpot339/2Wiki253/MuSiQue637。runtime仅id/question，gold/答案sidecar只离线。语料共1229段，dev全部gold在新corpus中，内容hash完整，输出experiment/experiment_results/sef-retrieval-development-v1/inputs。原始数据/共享索引不改。

42_build_retrieval_dev_index.py为独立Native graph构建，plan默认，执行仅experiment-owned副本；本机QA/embedding身份通过。Hotpot计划NER+triples约678请求。实际启动后发现OpenIE响应未满足named_entities JSON，多次warning，及时停止拥有PID735888（未停止共享服务）。输出/indexes保留为不完整诊断，未标built/sealed，未用于dev QA。

## 具体问题

src/hipporag/information_extraction/openie_openai.py的ner第115—125行在parse failure返回empty unique_entities并metadata.error，triple第158—170也返回empty triples/error。不能把这些空结果直接当有效无实体/无关系的索引。本次没有修改底层共享库。

## 下一步

需在实验拥有的构建器添加严格OpenIE包装：原始输入/请求不变，格式失败有界重试，记录raw响应、finish_reason/usage、每段success/error；失败不能默默进图，完成才能封存。先少量passage连通检查，再建完整开发corpus。该库index不是per-query测量，此index准备不替代QA1/10/100门禁。

不改变测试集或挑选容易问题，不使用gold修生成内容。因为构建执行路径需修复，下一候选独立输出，旧目录原样保留。若后续同时token限制导致truncation，则明确失败停止，不擅自增加预算。

当前分类验证阈值及curated dev100结果已存在，但仍不能认定实际检索最优，selected_sef_models.yaml保持.009/.569。论文未改，无最终full实验。
