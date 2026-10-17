# DSRR逐项修复与回归进度

日期2026-10-17，用户要求所有问题逐项定位修复回归。本文件不将未完成项称完成。
Rollback6147740/tag baseline-before-dsrr-comprehensive-repair-20261017。实现候选均独立输出，不改旧full结果、不启动12000队列；本地Qwen非thinking、DeepSeek新增0，原3000离线分解复用。

## 已实施

旧SequentialRescue opt-in repair_mode=True，默认False保留历史行为，尚未推广正式runner。输出lines_v1，短编号引用、raw响应保留。

- B1：精简模型history、完整trace保留；精确token预算下确定性丢低优先级passage，证据库不删；为原题final/fallback预留1次调用；工作集working_context/context_fit事件可审计；不再超限原样重试。当前是按篇裁剪，单篇超大不能裁句，明确insufficient_execution_budget。
- B2：seed带retrieval_feedback（上轮query/new passage IDs/count/answerable），重复时每step最多1次纠正，不虚增retrieval rounds，仍重复走fallback；缺失关系暂用unresolved_question而非伪称已识别精准关系。
- B3：先测最终整合提示词，无效；再验证隔离tentative history，最终从原题和累计预算内证据独立回答。保留链history在trace，非模型final输入。无新检索时该模式实际等价direct、额外链调用无净收益，不宣称分解改善。
- C1：每辅助step首次拒答后最多1次现有证据阅读重试，只有启用补救时触发，不加入复杂resolve/route/recheck五分类。
- C2：累计证据与工作集分离、引用必须来自实际发送工作集；当前证据指标主汇总仍累计口径，需补working-context独立评测。
- C3：新增保守静态计划风险标记，不改Array、不用Gold自动删步骤；未知前提通过独立final隔离，未声称自动修复分解逻辑。

## 回归记录

52项相关model-free测试通过，含引用/截断/拒答、预算裁剪、最终调用预留、重复seed一次纠正及终止、阅读重试、原新engine兼容、静态风险标记。

|候选|输出根|固定前10 direct EM/F1|chain EM/F1|结论|
|---|---|---|---|---|
|v3/f16235e|line-protocol-repair-v3|60/75.6667|50/65.6667|最终提醒无效，hold退化|
|v4/32b28ff|line-protocol-repair-v4|60/75.6667|50/73.6667|仍有指令混杂，hold|
|v5/bb1d1fe|line-protocol-repair-v5|60/75.6667|60/75.6667|与direct一致，非增益|
|v6/3f2831d|line-protocol-repair-v6|60/75.6667|60/75.6667|10题无退化，进入100审计|

每候选都从同canonical第1题smoke1，再固定前10，没有移动样本。context固定Native20，retrieval禁用，rounds_per_step0。各候选请求缓存复用，逻辑calls不等于新API；严禁重分解。v6 direct10calls chain34calls，失败0。共同Recall1/2/5=45/70/85%、full5=70%、FCR90%、平均context字符14090.3。全部Gold仅评估阶段读取。当前缺ER/工作集分开指标、墙钟与真实新HTTP汇总，须补审计后再作资源质量结论。

v6前100回归后台进行中，日志owner/logs/repair-v6-smoke100.log，未产生最终summary前不称通过；不自动进入full。source3f2831d。

## 未完成与后续必须项

- [ ] v6固定100完成后逐题审计，尤其baseline对→错，不能只看均值。
- [ ] 真实online retrieval固定1/10机制回归（当前seed机制只有model-free测试）。
- [ ] 原溢出案例用真实tokenizer定向回归，与canonical门禁明确区分。
- [ ] 按working_context重算证据覆盖，不用累计context掩盖裁剪损失。
- [ ] 全3000计划静态审计并人工抽检；不自动重分解。
- [ ] DCD互补/SEF丢gold的离线案例归因，未改配额/阈值，不能声称已修。
- [ ] 错误协议恢复/基础设施deferred与失败分离，审计总请求usage。
- [ ] selective chain属新策略，未实现，需有证据才设计。

整体selection=hold，尚无质量增益证明；用户要求的“所有问题修复完成”目前未达成，需继续实测而非保证全部根因已消失。此前旧full暂停保持，论文未更新。
