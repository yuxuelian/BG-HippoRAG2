# 热态成本10题审计与继续判定

## 范围和冻结

用户回复“允许”，授权修复冷热计时和请求账本并继续成本诊断；未明确跳过规模门禁或允许有回归的100题。本轮从同一首题重新完成四臂1→10。source9041d23，rollback159e327。未改QA/事实prompt、候选算法、阈值、数据/索引；未调用非localhost API。

新测量：results/warm-ledger-01/{arm}/hotpotqa/metrics-{1,10}.json。已有repair-01保留不覆盖。

## 已修复

- SEF服务返回cold_start/load_seconds/batch_size；非评测文本热身独立记录，全部135次测量SEF响应cold_start=false。
- QA热身请求独立记录，不计评测延迟。
- 事实/QA/重排/SEF发请求前start、响应/error事件fsync到账本；汇总拒绝未知响应请求。
- detached queue不会被短工具调用超时杀死，逐item恢复成功文件，不重跑已成功ID。
- 服务初次在前三臂期间按120秒闲置策略退出；DCD+SEF preflight发现服务不可用，未进入测量。按同一源码在SEF臂前重新启动服务，队列复用前三臂既有summary，不重跑。生命周期仍保留懒加载/120秒，不为实验任意延长idle设置。

## 请求/协议核对

- 四臂各10成功、0失败、0重复，单数据集索引实例1，实际query并发峰值5。共享模型服务，不是独占GPU。
- 正式测量LLM82次（两次事实解析重试计入），重排20次，SEF135次，总账本237 start/237 response、0error/0unknown。
- 8次QA热身和2次SEF热身另记账，共90个LLM调用（含热身）；SEF服务最终137请求，测量135+热身2。
- embedding仍用现有适配器，计时包含在检索；HTTP未独立接入本请求账本，不声称整个嵌入请求网络账本逐调用齐全。
- Gold仅score脚本运行后读取；运行端只传id/question。索引fingerprint前后不变。服务batch日志有2/3/4/5等合并请求；最后已显式关闭本次SEF服务。

## 10题结果（不是全量论文结果）

| 配置 | EM/F1 | E-R/FCR | 检索ms | Dense重排ms | SEF ms | QA ms | 端到端ms |
|---|---|---|---:|---:|---:|---:|---:|
| NativeTop5 | .60/.7567 | .85/.70 | 3680.1 | N/A | N/A | 638.4 | 4318.5 |
| NativeTop20 | .50/.6567 | .95/.90 | 4143.9 | N/A | N/A | 2037.5 | 6181.5 |
| DCD-All | .60/.7867 | .95/.90 | 3627.9 | 323.8 | N/A | 1467.6 | 5419.4 |
| DCD+SEF | .40/.6533 | .90/.80 | 3386.3 | 258.4 | 1820.9 | 701.0 | 6166.6 |

完整Recall1/2/5、coverage5、full-support5、tokens、调用、context、fallback均在metrics文件，项目register已逐summary登记。selected fact coverage因无gold fact标注明确N/A。

## 回归诊断与选择

逐题记录：results/warm-ledger-01/same-prefix-quality-audit.json。

- NativeTop5参考F1.7867→.7567：Harrison County→Harrison，同上下文。
- NativeTop20参考EM.6/F1.7567→.5/.6567：A41→A41/A5117，同上下文。
- DCD-All参考.6/.7867→.6/.7867，一致。
- DCD+SEF参考.5/.6867→.4/.6533：Retina Display→Retina，同上下文。

这些差异没有证据允许通过Gold调提示词或挑答案来修复。计时协议修复成功不等于质量守卫通过。selection=hold；允许作为真实10题成本诊断，不替换论文主质量、不宣称加速或算法改善。正式100题未执行，三数据集全量未执行。

下一步若用户明确允许质量回归情况下进行成本诊断，可在冻结相同协议、同canonical前100题继续100题，复用已成功10题，四臂新增90题各、正常约720个LLM测量请求（最坏最多1080），另外热身。100题审计完成后才讨论全量；CatRAG/PropRAG不参与。不会将该10题成本直接填1000题正文。
