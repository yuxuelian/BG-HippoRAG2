# 单分支原生QA / JCR开关

`BaseConfig(jcr_enabled=False)`默认原生QA：qa_top_k切片、原PromptTemplateManager、Thought/Answer原协议及原解析。测试从上游d5c8329提取qa方法，比较相同输入实际messages和解析结果一致，不调用JCR。默认QA不做SEF/Dense选段；显式SEF/Dense标志报错，避免baseline混入扩展。旧sequential_rescue_enabled保留其历史路由，若需baseline必须false，不与JCR并开。

```python
# baseline，保留原生prompt和消息role
cfg = BaseConfig(jcr_enabled=False, sequential_rescue_enabled=False,
                 sef_enabled=False, qa_dense_top_k=0, qa_top_k=5)
# JCR，离线question-only分解映射，不能输入Gold
cfg = BaseConfig(jcr_enabled=True, qa_top_k=5,
                 jcr_subqueries={"original question": ["subquery1", "subquery2"]},
                 qa_tokenizer_url="http://127.0.0.1:12030/tokenize")
```

JCR由jcr_adapter独立调用GroundedJointChainRepairRunner，Native5、未见Native3、n+2、统一恢复；不改变原生prompt。映射缺问题明确报错，不默默退化baseline。JCR拒绝与旧DSRR/SEF/Dense同时开。原有实验独立runner不自动受新flag控制，不能将旧51.9 baseline重新贴成原生。

范围边界：这是库API的JCR核心路由，**不包含R8实验runner额外最终校验阶段**，所以不能将它称为已复现R8 full58.1。R8结果继续属于冻结experiment脚本；本次不修改正在执行的原生验证与JCR语义任务。后续如要library API完全等价R8，需把校验器独立抽出、明确版本化并做smoke1/100，不能隐式加入baseline。

测试：tests/test_jcr_mode_routing.py 3通过，覆盖上游原生实际prompt/解析相同、开关路由和互斥。未进行新模型实验，无质量提升声明。
