# QA 输出截断诊断

## 范围

只读检查部署/配置和历史失败缓存，4次本地HTTP请求复现，未改变实验runner、prompt、token预算、服务器或成功标准。诊断结果不写入实验结果。原始请求/响应独立保存于 `experiment/sef-budget-controls/results/truncation-diagnostic-v1/`。

## 已核验事实

1. 两后端窗口均12288，QA max_tokens=2000，temperature=0，enable_thinking=false且chat_template_kwargs.enable_thinking=false。
2. proxy只转发请求并替换model名称，不修改max_tokens。实际环境UPSTREAM_MODEL与PUBLIC_MODEL相同，后端端口12030/12031。
3. 两后端相同Docker image与只读模型挂载，区别包括max-num-seqs6/3、显存比例.72/.90和capture sizes；均KV int4_per_token_head。
4. 失败response是finish_reason=length，不是HTTP上下文过长错误；tokens明显小于窗口。
5. 同一请求固定temperature0，不保证不同后端/批次的逐token输出一致。当前观察支持后端/执行路径相关差异，但未隔离GPU、batch、KV量化或kernel因果。

## 原配置复现结果

| 原题/配置 | 后端 | Prompt tokens | Completion tokens | Finish | 观察 |
|---|---|---:|---:|---|---|
| 2Wiki Native Top10，292b6e2e0bda11eba7f7acde48001122 | cuda0:12030 |2360|2000|length|先写Lisbon，随后反复讨论context未含出生地与外部知识冲突 |
| 同上 | cuda1:12031 |2360|2000|length|同起始答案，正文反复自我修正，末尾仍无正常结束 |
| MuSiQue DCD-All，3hop1__152880_131926_89261 | cuda0:12030 |1753|47|stop|生成较长但结束的Almendares/Straits of Florida回答 |
| 同上 | cuda1:12031 |1753|2000|length|类似开头后持续讨论问题前提、城市/河流不一致，循环直到上限 |

四次响应reasoning字段均null，分析出现在content正文，不证明thinking控制未传递。模型chat_template对false会输出闭合空think块；关闭专用thinking不保证模型正文遵守简洁要求。模型正常停止也不代表答案正确；本次未用Gold判断/修改输出。

## 确认的问题与未确认原因

- 确认：不是输入10000+输出2000溢出12k窗口；这两题输入均小于3k。
- 确认：少数输入触发正文分析/反复自我修正，达到输出硬上限2000。
- 确认：2Wiki失败在两个后端均可复现，不能全部归咎单GPU；MuSiQue同请求在两后端本次结果不同。
- 未确认：模型本体、weight/KV量化、批调度/数值执行路径对差异的贡献。不能据4次诊断断言KV int4为根因。
- 实现缺口：max_input_tokens=10000虽在YAML中，当前直接拼接QA脚本未执行tokenizer输入限制。本次不是它导致，但需要独立输入长度审计。
- 额外复现身份问题：目录/served name标为AWQ，但模型config.json的quant_method=compressed-tensors、format=pack-quantized、weights.num_bits=4、group_size=32。目录名称不是量化方法证据；论文中的AWQ标签需核实真实转换来源，不能直接当作已确认AWQ格式。

## 建议的后续顺序

1. 保持现有full配置和失败记录；不把length开头Answer字段截取后计成功。
2. 对失败请求单独测试更明确的最终答案/不可回答输出协议，作为新的诊断条件，不混回旧实验。
3. 如需隔离部署原因，在独立服务比较KV精度/批设置，须先预算资源并授权，不改正在使用的后端。
4. 完整实验加入失败/格式违例比例和部署revision/量化身份；质量与协议成功严格分开。

本次4次请求均收到HTTP成功响应：1次正常结束、3次length。未启动新模型、未修改旧结果、未增加生成上限。
