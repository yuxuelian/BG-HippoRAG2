# 输出截断修复候选记录

基线bf36e41。旧full runner、生成配置、服务、已完成结果均未修改；不放宽length判定。诊断候选源码独立放在sef-budget-controls/answer_contract_v2.py和validate_answer_v2.py。

## 迭代与结果

1. 简洁单行+明确Unknown提示：两题x两后端4次均stop，但Unknown后仍附说明。初版判定过宽，修订为精确Unknown后不再记作协议通过。
2. 收紧12word、精确弃答：3/4符合，1次附说明，未推广。
3. 加格式示例：2/4符合，2次附说明，停止纯提示词修补。
4. JSON schema解码约束+answerable/answer：4/4正常stop、18output tokens，均显式false/null；返回Unknown。这是协议成功，不是答案质量成功。

共16次本地生成调用（另有/tokenize检查），输出2000上限/temperature0不变。没有追加EOS/换模型/修改KV精度，也没有通过截取Answer片段伪造成功。

## 结构化候选

命令（新目录，仅独立诊断）：

```bash
/home/kaibo/miniconda3/envs/dcf-rag/bin/python experiment/sef-budget-controls/validate_answer_v2.py \
 --request-dir experiment/sef-budget-controls/results/truncation-diagnostic-v1 \
 --output experiment/sef-budget-controls/results/answer-structured-diagnostic-new \
 --structured --execute
```

请求JSON schema只允许answerable:boolean和answer:string/null，禁止额外字段；string最大120字符，客户端还要求≤12words。未知要求false/null，响应必须stop；不一致仍失败。/tokenize按服务模板计入系统提示开销，执行10000输入与12288总窗口检查，超预算报错，不静默删证据。

## 选择决定与尚未完成

- 纯文本v2：hold，不部署，不具备稳定严格格式遵循。
- 结构化v3：hold，进入固定canonical smoke1/10质量与协议验证的候选；失败题不是canonical gate，更不能据此宣布full通过。
- 尚未把结构化协议接入旧full或重试失败项，旧输出与新输出不混用。若采用它，所有比较臂应在独立新条件下同prompt/schema重评，而不是只更改失败题。
- 现有10000输入限制缺口未在正在运行runner中修改，只在新验证入口落实；需后续统一opt-in实现/测试。
- maxLength/JSON约束不能保证语义正确，也未隔离量化/后端差异的根因。明确弃答可能影响EM/F1，所以必须质量门控。

结果来源：results/answer-v2-diagnostic-v1/v2/v3及answer-structured-diagnostic-v1。最后候选冻结da33601。未将runtime输出或数据纳入Git。
