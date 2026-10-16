# ABL02只执行新增DSRR四组full
rollback1b53da0；用户确认gcp为笔误，旧4组不核验/不运行。新owner独立ablation/ABL02-dsrr-only，不删除ABL01已有95题C000和可能未完成请求。
active C001/C101/C011/C111，3集canonical1000=12000问题条件。历史C000/C100/C010/C110只历史参照，不声称已核验同协议或严格配对8组。最终可以展示8行但历史来源/未核验明确标记。
DSRR开启所有组，单次ds_llm thinking分解globally共享（最多3000新调用，无review/repair/retry），QA/seed Qwen非thinking；DCD off初始Native20/rescueNative10，on初始15+5/rescue5+5；SEF只初始Native尾部独占候选，Native前5/Dense全保留，rescue一律无SEF。
数据/身份安全preflight仍保留（不等于旧结果可比性核验）；源码/索引只读、Gold仅后评分、单dataset索引共享workers5，数据集串行。Live HTTP/协议错误停止，不自动重试；全量大小门禁按明确用户指令豁免，旧退化不冒称通过。
预算3000硬上限原子预留，外部失败也计额度；同问题所有组共用一次计划。已有原始decompose严格payload匹配时可复用，不用旧reviewed final计划。历史旧4组结果无需可比性核验，候选输入/封存索引身份仍需安全核验避免错误数据。
- [in_progress] source freeze/三集cheap preflight
- [pending] 自动队列full4×3×1000
