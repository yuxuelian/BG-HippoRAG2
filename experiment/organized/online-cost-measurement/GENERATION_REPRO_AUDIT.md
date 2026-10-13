# 答案回归原因：固定请求复现诊断

## 结论与范围

**已证实直接原因：当前推理服务对完全相同请求的输出并不稳定，既有后端依赖，也有并发条件下的变化。**本次3道回归题，不改变问题、有序上下文、system/user prompt、temperature0、max_tokens2000、thinking=false，两种答案都复现。这排除这些题的上下文变动和解析器截断作为必要原因，不表示所有RAG差异都可归于生成。

底层原因仍未定位：不能仅据此断言是某个kernel、int4 KV、CUDA图或vLLM bug。不同GPU硬件及运行配置均是混杂因素，尚未做单因素隔离。

## 实验

源码冻结5e38e9b，回滚9eedcd0。执行diagnose_generation_repeatability.py。3个固定请求×3路由（9999代理/12030 CUDA0/12031 CUDA1）×（3串行+5并发）=72次localhost QA调用，全部成功0失败；无重试，不读取Gold、不改提示词、不挑最好答案、不改/重启服务。

每题跨路由/模式payload SHA256完全相同；原文、usage、finish_reason、响应头在逐call输出。输出results/fixed-payload-01/summary.json、manifest.json、service-provenance.json和items/*.json。无索引实例/模型权重加载，只读取有序passage文本。

## 观测

| 问题/输入配置 | 路由 | 串行3次 | 并发5次 |
|---|---|---|---|
| Harrison County / Native5 | pool | Harrison×3 | Harrison×2、Harrison County×3 |
| 同上 | CUDA0 | Harrison×3 | Harrison×2、Harrison County×3 |
| 同上 | CUDA1 | Harrison County×3 | Harrison×1、Harrison County×4 |
| A41 / Native20 | pool | A41×3 | A41×4、A41/A5117×1 |
| 同上 | CUDA0 | A41×3 | A41×5 |
| 同上 | CUDA1 | A41×3 | A41×3、A41/A5117×2 |
| Retina Display / DCD+SEF | pool | Retina×3 | Retina×1、Retina Display×4 |
| 同上 | CUDA0 | Retina×3 | Retina×1、Retina Display×4 |
| 同上 | CUDA1 | Retina Display×3 | Retina×3、Retina Display×2 |

这些答案和前述回归完全对应。temperature0是贪心解码设定，并不跨硬件/动态batch保证位级确定性。

## 服务身份检查

- 9999是slot_aware_proxy，容量感知路由到12030/12031；不是单实例。两者public/upstream model均Qwen3.5-9B-AWQ-4bit，代理会覆盖返回model字段，不能凭/models单一名称推断执行节点。
- 两后端均只读挂载相同主机模型目录、模型名，均TRITON_ATTN与int4_per_token_head KV；但CUDA0最大并发6/cudagraph1,2,4,6，CUDA1最大并发3/cudagraph1,2,3，GPU型号不同。
- Docker image/container启动身份、启动命令、挂载、routing env及模型config/tokenizer/template hash已保存，无导出凭证。历史请求未保存实际执行后端，因此无法逐题证明过去哪次被路由到哪张GPU。

## 对实验的影响与下一步

- 不应将3个差异简单解释为算法性能下降；相同证据输入下生成输出变动已经足以改变EM/F1。
- 不应为通过门禁而改prompt、挑答案或换到本次答案更好的后端；本次只是诊断，不选冠军。
- 后续成本测量若继续，应记录每个请求实际后端；在固定后端/固定负载方案下可提高可重复性，但本次直接后端并发仍会变，固定后端不保证绝对确定。
- 若目标是与旧1000题质量对照，应优先保持已冻结答案作为质量表依据；新在线成本另作资源测量，不能静默拼接两者为同一完整运行。
- 后端、并发或推理数值设置的变更应先冻结独立方案，重新做同题门禁；不重启/篡改共享服务未经用户许可。
- 未启动100题/full，未改论文结果。

调用预算与实际：计划72，成功72，失败0，缓存复用0（不使用应用缓存），prompt144600/completion401/total145001 tokens。全本机服务，无外部付费请求。
