# v5实验：SEF保护统一口径

用户指定版本v5及owner experiment/experiment_results/v5，要求持续执行不询问版本命名。baseline c55e95b16101b5e3b7072b1f23245ccef3115211。

## 复用与复制

4组已完成保护结果×3集共12000条件不重跑：Native20 Dense-SEF、Native-xN、DCD Dense-SEF、DCD Random-SEF。全目录复制到v5/reused/，原目录保留；main-arms.json索引12个full arm，reuse-manifest逐文件SHA256验证来源与副本一致。复制而不是破坏性move，保存原contract/script hash。

unified-qa-full-01中Native5/10/20、DCD-All基线完整复制；冻结Native20/DCD-All候选复制v5/frozen-candidates/full。原旧候选文件里的答案不作为v5质量结果。sef-test-sensitivity-01/sef-followup-full-01/sef-threshold-boundary-01复制仅作为continuous score和完全相同QA payload缓存：未保护策略的summary不能冒充v5保护结果。DCD候选分析从复制候选离线计算，无新检索/索引构建。

## 唯一新增运行范围

启用native_keep_top_k5/dense_keep_top_k5的Native20 Dense/Random保护敏感性，每条件canonical1000，数据集串行、workers8、直接full(human_authorized_gate_skip1/10/100)。01等历史原始结果不覆盖。21读取v5 frozen候选与v5 reused完整分数，模型/hash/runtime/index/order核验，过滤保护key之后只使用剩余分数，零新SEF API/模型加载。QA固定loopback9999 Qwen3.5-9B-AWQ-4bit/temp0/max2000/thinkingfalse两旗标，一次受限格式恢复、协议失败停止。

网格：Dense 0/.003/.009/.03/.06/.1/.2/.4/.6/.8/.9/.95/.98/.99/.995/.999/1，Random 0/.2/.569/.85/.9/.95/.98/.99/.995/.999/1。每group遇首个相对F1下降>=2%则停止向高tau推进；若没有正tau满足<2%损失，则向下按Dense .001/.0003/.0001/.00003/.00001、Random .1/.03/.01/.003/.001/.0003/.0001/.00003/.00001补测到首个满足。tau1仍不越界标范围耗尽，不强行取消保护制造下降。

最多84个初始网格full条件+42个低阈值条件=126000条件上限，实际提前停止/合法请求复用通常更少；每请求最多一次受限恢复，上限额外126000次，local only。正式Dense.009/Random.2已完成组不重新推理；同payload零新调用；tau0合法复用无过滤答案。该曲线描述性，不修改正式模型/阈值。

## 输出

v5/status.json、logs/、scripts/、configs/、<dataset>/<family>-tau-*/items|scores|requests|summary-1000.json、sensitivity/<dataset>/<family>.json。所有新增结果写v5，原快照只读。后续论文数据来源统一由v5登记取数，论文不出现v5或模型替换沿革。运行完成前不能拿旧无保护曲线当新结果。

预检H Native20 .003计划1000通过，source SHA拷贝通过；21/22 AST和prefix保护单元检查；当前没有其它活动QA队列。开始前freeze source；不自动覆盖手稿。选择状态hold，等待所有full审计。
