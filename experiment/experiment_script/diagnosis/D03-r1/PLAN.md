# D03-r1路径表示修复

rollback9ea0ddb；旧D03输出/源码不覆盖，新的源diagnosis/D03-r1和输出diagnosis/D03-r1。
修复：自然事实subject/relation/object与traverse forward/reverse分离；question锚点可以描述性短语，通过带原文quotes的binding映射到canonical entity。确定性校验仅验证实体出现、路径遍历连续和引文；语义verifier必须全部通过，检查alias/描述及年份身份，不能只凭同段共现。
独立虚构fixture Arin/The Swift→Club B←City C验证别名/反向遍历，未使用评测gold。比较/多分支仍abstain，不放宽断链/原文grounding。
其他D03合同不变：固定DCF最终集合，默认原序，接受路径只在路径原位置交换，非路径位置不动；proposal3500/verifier600/QA2000，thinking双false，loopback9999，无reranker/SEF/本地加载。最多三集100各proposal/verifier/QA/限定恢复一次=300×4次，缓存可减少。Gold仅生成后评分；失败请求停止，无网络自动重试。
门禁canonical1→10→100，workers5，数据集串行。10题退化F1>2pp/EM>5pp hold；无接受/交换hold_no_intervention，不为激活调参。通过自动100，full需新授权。select hold，质量champion不变，未修改论文。

- [in_progress] 实现/7项独立fixture测试/冻结
- [pending] 同首题重启三集1/10，符合门禁集100
- [pending] 路径grounding/局部位置与答案逐题审计
