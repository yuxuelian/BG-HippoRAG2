# ABL01 三组件全量2×2×2消融设计

状态：设计已冻结待预算确认；未启动full。用户要求“设计完整消融、全部加入队列、直接full”，可作为本计划三集各1000题的大小门禁豁免；不代表此前退化已通过。外部付费预算须明确报告后确认。
rollback:2a6a250d74bc60f19873f533f93b3841c13aa3b9

## 组件与统一设置

- DCD：启用时初始Native15＋独立Dense raw30重排5；关闭时Native20、Dense0。两种初始unique候选上限均20，但DCD去重后可少于20，不声称实际等K/token。过滤前完整候选来源保存。
- SEF：启用时Native前5及Dense全部免过滤，只评分Native尾部独占候选；关闭则原池全保留。Native20单分支启用SEF保护前5。Dense0并不是关闭Native保护。
- DSRR：开启执行当前完整组件（ds_llm thinking分解＋审核＋至多一次修订、Qwen累计历史/解析/失败反馈/路由/补检索），不做内部补丁消融；关闭为同输入context单次结构化Qwen QA。
- **DCD开关贯穿初始与DSRR补检索**：开启时补检索Native5＋Dense5；关闭时Native10＋Dense0，均最多10条且SEF强制旁路。否则w/o DCD组会通过DSRR偷偷使用Dense，不能称真正移除DCD。该全局语义与原固定5＋5 rescue有所不同，属于本消融预声明，不偷改既有结果。
- 补检索默认每失败子问题最多3轮、整题40生成调用，输入8000/window12288；不静默裁剪。计划预算读取ds_llm max_tokens10000，审核2000/修订4000，QA/seed沿当前候选1200，route1000；provider thinking双true，Qwen双false。
- 相同问题的分解/审核只由问题决定，跨4个DSRR on条件共用经过校验的唯一plan，不重复调用；每个条件QA/history/补检索仍独立，不按gold挑响应。planner缓存成本按实际一次及部署每次口径分开报告。
- 完整候选在同数据集单只读索引上逐条件复用；不同条件最终输入可不同。单dataset进程共享index，workers5有界，dataset串行，不能预加载三索引/每worker复制index。

## 八组正式矩阵

| ID | DCD | SEF | DSRR | 初始候选/生成 |
|---|---|---|---|---|
| C000 | 关 | 关 | 关 | Native20 → 单次QA |
| C100 | 开 | 关 | 关 | Native15＋Dense5 → 单次QA |
| C010 | 关 | 开 | 关 | Native20 → Native-only SEF → 单次QA |
| C110 | 开 | 开 | 关 | Native15＋Dense5 → Native-only SEF → 单次QA |
| C001 | 关 | 关 | 开 | Native20 → 完整DSRR；rescue Native10 |
| C101 | 开 | 关 | 开 | Native15＋Dense5 → 完整DSRR；rescue5＋5 |
| C011 | 关 | 开 | 开 | Native20 → SEF → 完整DSRR；rescue Native10无SEF |
| C111 | 开 | 开 | 开 | Native15＋Dense5 → SEF → 完整DSRR；rescue5＋5无SEF |

基础组C000需保留为配对参考，不能用不同generation prompt的旧Native20分数代替。主比较完整C111 vs C000；移除单组件C111 vs C011/C101/C110；其他组合揭示组件交互，不分析内部补丁各自收益。仅限同canonicalIDs、模型/索引/评价对齐结果。

## 数据与调用预算

三集HotpotQA/2Wiki/MuSiQue各canonical1000，8条件×3集×1000=24000问题条件。其中DSRR on12000，off12000；plans按3000个唯一原问题共享。
当前可复用计划最多114个（Hotpot100、2Wiki10、MuSiQue4，运行中还会增长），必须核验plan模型、thinking、prompt、预算、审核/修订协议及问题ID；不能无条件复用、不能将未完成请求当0消耗。
**最保守外部预算：3000问题×(分解1＋审核1＋修订最多1)=9000次新DeepSeek调用。**若114计划全部可兼容复用，则至少可省228次基础分解/审核，保守最大新增8772，实际依plan失败/修订/新响应数减少。最终批准采用9000硬上限、零自动重试；历史失败已执行成本不抹除。
现有DeepSeek配置max_tokens10000，审核2000、修订4000，因此仅输出理论上限3000×16000=4800万token（未扣缓存；输入另计），绝不是预计花费。thinking时推理token也计费，不能按可见JSON长度估算。价格以provider当前账单为准，本计划不伪造费用。
本机Qwen：off最多12000，on最多12000×40=480000，合计最多492000次（含fallback但不含错误恢复重试）；payload完全相同可减少，worker数不乘预算。rescue最多每题5步骤×3=15，12000 on最多180000轮检索；每轮按DCD开关走对应检索，无SEF。embedding/图recognition/reranker/SEF另记组件成本。

## 授权、停止与失败处理

用户本轮明确full，记录human_authorized_gate_skip（1/10/100大小/质量排序豁免）；已知2Wiki10退化：off80/80、DSRR70/70，不能隐去。MuSiQue10尚未完成（本次设计时）。full进行描述性完整矩阵，不自动promote。
仍做cheap preflight：完整seal/模型/checkpoint/QA tokenizer/有效thinking/共享配置hash/只读路径/资源余量。现有smoke队列释放后再开full，不并行抢模型或index。
网络503/超时/不确定请求停止该工作队列并落盘，不全批自动重试；协议错误不能排除样本后假称1000完整。失败item保留，summary含requested/completed/failed/missing。单题不能答是语义fallback，不等同HTTP失败。
初始候选、planner、每次生成/检索有started/responded和payload hash；原子success item是恢复权威。resume扫描canonical首ID，跳过契约一致success；不凭游标。--force只能新owner版本不覆盖历史。

## 输出与评价

源experiment/experiment_script/ablation/ABL01；输出experiment/experiment_results/ablation/ABL01，按dataset/condition/items、requests、traces和summary-1000.json。全局plan缓存与候选缓存只属于本owner。该目录尚未产生full结果。
所有gold只运行结束后离线读；报告EM/F1、初始/最终ER/FCR、Recall1/2/5/coverage/full5、完整链条件EM、context/token/calls/墙钟/失败/route恢复/seed重复。内部执行只诊断，不当额外贡献。
10000次paired bootstrap seed42；EM/FCR exact McNemar、F1 Wilcoxon；预声明主检验族每指标4比较（C111-vs C000/C011/C101/C110）×3集=12 Holm，其他组合只描述；不能根据显著性挑族。无多种子训练泛化声称。

## 待预算确认后的实施顺序

1. 人工确认本文件完整矩阵、DCD全局开关及最多9000新外部调用预算。
2. 完成统一配置/runner实现、无模型8组开关测试，source-only冻结。
3. 初始数据/模型/资源cheap预检及全量授权文件绑定hash。
4. 当前smoke退出后dataset串行：每集先准备初始候选/唯一plans，按C000/C100/C010/C110/C001/C101/C011/C111运行，成功逐题复用。
5. 每组全量后计数和指标登记；最终输出8组×3集矩阵与整体组件效果，不改论文直到人工审阅。

**设计文件和队列清单不表示实验已经启动。当前外部预算确认尚未获得，禁止默认发9000请求。**
