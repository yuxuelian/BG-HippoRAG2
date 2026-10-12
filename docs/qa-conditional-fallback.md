# Answer 长输出的条件兜底重试

用户指定：不全局改为结构化。普通文本QA保持原样，仅Answer开头、输出不结束的长token响应才结构化重试。

## 实现

独立入口：`experiment/sef-budget-controls/truncation_fallback.py`。基线39e3923，冻结实现3600360。

触发条件必须同时满足：
1. 原响应只有一个choice，content以Answer:开头；
2. finish_reason=length；
3. usage.completion_tokens达到原请求max_tokens。

未同时满足条件不请求结构化；正常stop、缺失usage、普通HTTP错误和无Answer推理不触发。兜底最多一次，不递归、不无限重试。max_tokens、temperature、上下文和原消息保持；附加格式恢复指令，并使用JSON schema约束答案或显式弃答。原截断文本不传回模型，避免延续自我反复。

## 实测

2Wiki Native Top10原失败请求，完成1次本地兜底：retry prompt2443/output18，finish=stop，answerable=false/answer=null，输出Unknown。只说明协议恢复成功，不说明答案正确。

原失败tokens2360+2000与恢复tokens2443+18分开记录。更早历史尝试缺完整账本，不将两次总和声称为全部调用成本。请求/响应保存在独立`results/conditional-fallback-two-wiki-v1/`。

## 命令

```bash
/home/kaibo/miniconda3/envs/dcf-rag/bin/python experiment/sef-budget-controls/truncation_fallback.py \
 --request experiment/sef-budget-controls/results/truncation-diagnostic-v1/two-wiki-top10-request.json \
 --response experiment/sef-budget-controls/results/truncation-diagnostic-v1/two-wiki-top10-12030-response.json \
 --endpoint http://127.0.0.1:9999/v1 --tokenizer-endpoint http://127.0.0.1:12030 \
 --output experiment/sef-budget-controls/results/conditional-fallback-new --execute
```

默认仅计划。输出只允许本实验results下新目录；tokenize检查含模板的10000输入/12288总窗口，不静默删证据。结构化回复必须stop、合法JSON、准确schema及一致弃答；解析错误/转义损坏仍失败。8项相关测试通过，包括转义引号、格式损坏、窄触发、保持预算、禁止递归。

## 对现有full的影响

没有将候选v2/v3全局接入，也没有修改运行中的run.py/主runner。该入口是单独恢复工具，不会自动把结果覆盖到旧full。若将兜底结果纳入正式汇总，必须标记条件恢复策略、fallback次数/成功/失败和实际额外成本，同时报告普通文本结果与恢复后结果，不能把旧条件成功文件无痕替换。自动接入现有full仍待实现与批准的恢复登记。

先前文档中建议全组结构化重评已被用户新要求替代：结构化仅是条件兜底，不是主生成协议。
