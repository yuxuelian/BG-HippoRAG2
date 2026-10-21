# Native10 / Native-Matched full1000

按用户明确授权smoke-1后直接full，仅两个新增臂；未重跑正式Native5/DCS。早先误启动四臂队列产生Hotpot Native5 974题后停止，不纳入正式统计；原始未完成诊断保留native-matched-v1。

正式产物已从native-controls-v2移动至experiment/sealed/full1000-three-datasets-v1/native-controls-v2，含三库各两臂1000题、smoke-1、逐题快照/分数和summary.json。独立SEALED.json覆盖9805文件，全部hash和只读验证通过，父seal不改写。当前script-v1已有执行脚本版本941475e；新增finalize_native_controls.py为纯离线评分/封存脚本，backfill_native_controls.py为论文回填脚本，无模型调用。

|数据集|Native10 EM/F1|Matched EM/F1|DCS−Matched EM CI95|历史DCS Native前5一致题数|
|---|---|---|---|---|
|HotpotQA|59.8/75.66|56.2/71.51|+3.3pp [1.6,5.0]|933|
|2Wiki|58.1/64.55|55.5/62.17|+2.0pp [0.0,4.0]|1000|
|MuSiQue|29.5/38.01|29.1/37.40|+0.2pp [-1.9,2.3]|910|

每个新增臂1000次QA，API真实usage按逐题求和与进程总数一致。生成预算2000，达到预算题数亦已保存在summary；SF1仍空。所有QA上下文核验为Top20缓存有序前缀；Matched K逐题等于封存DCS初始数。缓存缺失则失败关闭，无PPR或分解模型调用。

论文消融A效果/B规模及生成成本面板已回填，保留既有Native5/DCS。正文删除“四条件严格同快照重跑”误述，明确仅问题与段落数量配对，token数不相等，Hotpot/MuSiQue历史起点不完全一致，不作严格因果归因。MuSiQue答案差值CI跨0，不宣称优于。

双轮XeLaTex编译成功，PDF12页，无未定义命令/引用和Overfull，仅字体替代警告。未自动提交父论文仓库；不处理用户其他实验目录变动。
