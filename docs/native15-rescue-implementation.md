# 在线Native15/Dense5＋逐步QA失败补检索

## 冻结与回滚

实现前源码/需求冻结：`ad2b4ac`。
Tag：`baseline-before-native15-rescue-20261016T110214Z`。
该tag只覆盖Git已跟踪源码与此次需求；无关工作树改动/删除未提交、未覆盖。数据/索引/结果/凭证不入Git。

## 已实现

- `BaseConfig`、`main.py`默认Native15、Dense最终5、raw Dense30；Native上限30、Dense上限10，Dense0允许关闭分支消融。
- 新选择器`qa_rescue.select_initial`：Native前5及Dense全部强制保留；Native尾部中被Dense命中的候选也保留且不评分。只评分Native尾部独占段落；最多初始40，不隐藏截20。
- 新`SequentialRescue`状态机：问题分解→全context+全成功历史逐步作答；answerable=false才生成单seed→双通道默认5/5→去重累积→同子问题重答。失败答案不进历史，新证据后续步骤可见。
- 每失败步骤默认3轮补检索，初答另计；每题总轮数、生成调用数、输入token和context window均可配置。重复seed停止；零新增仍重答并允许下一不同seed。
- 达上限后原题/累计context一次结构化fallback，再失败Unknown。无gold/冻结答案文件依赖。
- `HippoRescueAdapter`接入真实`retrieve()`和全语料`dense_passage_retrieval()`；Dense严格重排，无服务/短列表/无效索引即错误，不把fallback当重排成功。Rescue不调用SEF。
- 初始SEF身份验证endpoint/checkpoint/max_length；Dense全旁路。SEF使用已有分类器，未训练新权重。
- token预算要求配置QA服务精确`/tokenize` endpoint，完整messages计数，不使用字符估计；超预算不截原文。
- 新流程`qa()`返回最终累计docs/IDs/provenance/trace，旧doc_scores清空，避免旧分数错配新池；初始/最终检索评价分开返回。
- 默认5个query worker，共享同一HippoRAG索引，每query独立适配器/HTTP/上下文/历史；不复制索引，图底层既有PPR锁未变。
- 可选`qa_trace_dir`：逐题request/response事件原子写入trace，完整success原子写items；同question+config+source+manifest+初始docs匹配成功结果复用。未完成旧trace含不确定请求时停止人工审计，不盲目重发。该核心保存器不是完整实验门禁runner，正式实验仍需canonical IDs/预算/metrics register审计。

## 启用方式

旧`rag_qa`生成路径仍默认兼容，显式设置`sequential_rescue_enabled=true`或CLI `--sequential_rescue`启用在线策略。初始SEF单独`--sef`启用；关闭SEF不影响rescue绕过SEF。不能把未启用新开关的旧路径称新方法。

```bash
python main.py \
  --rag_type hipporag --dataset musique \
  --llm_base_url http://127.0.0.1:9999/v1 \
  --llm_name Qwen3.5-9B-AWQ-4bit \
  --sequential_rescue \
  --qa_top_k 15 --qa_dense_top_k 5 --qa_dense_candidate_top_k 30 \
  --reranker_base_url http://127.0.0.1:12002/v1 \
  --reranker_model_name bge-reranker-v2-m3 \
  --sef --sef_endpoint http://127.0.0.1:12003 \
  --sef_checkpoint /absolute/path/to/registered/checkpoint \
  --rescue_rounds_per_step 3 --qa_workers 5 \
  --qa_tokenizer_url http://127.0.0.1:QA_SERVER_PORT/tokenize \
  --qa_trace_dir /absolute/path/to/new-owned-run
```

**这是参数示例，不可直接作为封存索引实验命令**：main仍是通用reproduce入口，其save_dir/embedding/索引producer身份必须与目标索引匹配。`--read_only_index`禁止重新index，但不替你解决索引身份。正式共享封存实验应使用专属dataset-local runner，先做preflight和1/10/100门禁，不能用main默认强行打开旧索引。
QA proxy可能不提供/tokenize，须明确指定实际同模型/同chat-template tokenizer端点；没有该能力先停止，不绕过预算检查。

Python也可`BaseConfig`显式配置后调用`rag.rag_qa()`。StandardRAG不启用此图检索补检索流程，CLI会拒绝此组合。

## 保持不变的历史路径

历史`modernbert-sef/sef_selection.py`及冻结实验配置仍保留旧保护语义用于复现；新核心选择器独立实现新Native-only规则。历史结果/候选不改写，也没有把10+10旧结果当15+5新性能。
现有`retrieve_ircot`保持原算法供对照，不把它接到新状态机：新模块只返回结构化短答案和seed，无自由思维链。

## 已知边界

- 新策略只在模型明确不可回答时补检索，不能自动检测自信错误。
- 引用ID校验不等于证据蕴含验证；新证据冲突不隐式篡改历史，模型应报告无法唯一回答。
- Core QueryStore可以跳过成功问答，但`rag_qa`在进入QA前仍可能执行初始检索；完整实验runner应优先在初始化调用前扫描成功item，避免重复retrieval成本。
- 精确tokenizer与真实API服务协议尚需在线preflight；单测不证明线上质量或费用收益。
- 新生成器依赖OpenAI-compatible结构化response_format以及完整usage/finish_reason；不支持者报错，不静默降级。
- 补检索触发中的seed/QA开销按事件记录，embedding/图内LLM/reranker/SEF的完整GPU时延/请求账本仍需实验runner分组件登记；不得把生成token等同端到端成本。
- Native/PPR底层本来可能dense fallback，需读取检索trace作实验审计，不能声称每题都实际PPR。

## 验证

focused模型/API-free tests覆盖Dense免评分/重叠优先、40候选、证据累积provenance、同子问题3轮重试、历史继承、重复seed/零轮次/预算/无效引用停止、核心QA接线及成功保存复用。真实模型质量实验尚未运行。

实际验证：28项focused pytest通过；dcf-rag环境unittest的test_regressions 33项、test_hipporag_state_consistency 6项通过；main.py --help和源码AST通过。系统Python torch存在NCCL动态符号问题，故回归改用dcf-rag环境，未修改依赖。另test_rerank现有3项中1失败（未初始化DSPyFilter缺last_usage），在冻结基线同代码已存在，此次不改无关实现。
