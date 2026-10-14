# ModernBERT v4数据构造完成

来源冻结31e7811；回滚3dd0f0699e45f2265cdb03cc1dfdec327cf07ba9。执行13_build_modernbert_v4.py/14_audit_modernbert_v4.py，smoke train/dev各160pair审计通过后full构造。只调用本机BGE embedding，不调用LLM/QA，不训练，不改论文。

结果：SEF/dataset/versions/v4/pairs/train.jsonl 54000；validation.jsonl6000。每集20000pair，正负各10000；train每集18000、dev2000。

| split/dataset | pairs | unique queries | max ModernBERT tokens | >512 pairs |
|---|---:|---:|---:|---:|
| train Hotpot |18000|4500|1043|183|
| train 2Wiki |18000|3755|1219|557|
| train MuSiQue |18000|3250|1204|239|
| dev Hotpot |2000|500|861|24|
| dev 2Wiki |2000|416|843|53|
| dev MuSiQue |2000|361|1069|25|

全体输入60000，>512共1081，>1024共12，最大1219，>2048为0。限长计算包含完整XML问题/段落及CLS/SEP，无截断。最大不到2048是实际样本分布，不为凑长输入填充文本。

完整gold分组：每query m正/m负，MuSiQue必须完整gold等hop；train2/3/4hop各6000pair，dev664/672/664。继承v2问题split，原始answerable train恢复完整内容；排除固定评测3000题ID/hash、问题答案泄漏，同题/标题/答案实体/近重复负例排除。

审计SEF/dataset/versions/v4/audit.json status passed：pair唯一、query split无交集、全部原始gold/aliases正确、所有输入<=2048且存储length一致。额外核验选中dev gold-query在train-only负例池出现次数0。原MilvusDB SHA256前后不变，仅v4/mining-index独立副本执行搜索。旧v1/v2/v3未覆盖。

关键文件：pairs/manifest.json（构造），audit.json（审计），build_config.json（协议），splits/*_queries.jsonl（来源分组），groups/{train,validation}/*.json（成功恢复 authority），build.log/audit.log。audit-samples.jsonl提供60条分层抽样，弱负例质量是排除规则检查，不冒充人工语义标注。

输入上限/Tokenization不同导致所选query/负例可能不同，不能将未来ModernBERT结果对旧BERT结果的全部差异解释为模型能力。若纯模型对照，需在相同数据/候选集合上对比，并单独报告长度差异。

数据/索引副本/日志不提交Git；只冻结源脚本与耐久文档。未执行训练，下一步可做ModernBERT二分类加载/前向检查及训练配置。
