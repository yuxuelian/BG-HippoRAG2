# 需求理解文档：Native15＋Dense5、Native-only SEF与逐步问答失败补检索

**状态：需求确认稿，尚未实现或运行。**

本文依据用户最近两项需求和当前源码整理。当前代码核对基线：`d9e92e0ba02c3625d94035596c3436260ff85986`。本次仅新增需求文档，不修改模型、算法、运行配置、论文或历史结果。

为防止把建议当成用户已确认要求，全文采用以下标记：

- **明确要求**：用户已直接指定，应作为实现约束。
- **建议默认**：为形成可实现的完整流程提出的默认解释，需用户确认。
- **待确认**：存在多种合理实现，不应在编码时静默决定。

---

## 1. 总体理解

这不是单纯调整Top-K，也不是重新运行现有Native20实验，而是形成一条新的在线端到端流程：

1. **初始检索与过滤**：默认Native/PPR Top-15和独立Dense重排Top-5。保留Native前5免过滤，Dense全分支免过滤；仅对其余Native候选执行SEF。
2. **问题分解与逐步问答**：按当前独立逐步QA方式，使用全部当前上下文和此前所有成功问答推进子问题。
3. **当前子问题无法回答时补检索**：由模型结合原问题、当前子问题、历史问答和全部已知上下文生成一条针对缺失信息的查询种子。
4. **每次补检索取Native5＋Dense5且完全不启用SEF**，将新增证据并入上下文，重试同一个失败子问题。
5. 仍不能回答时继续生成下一条种子并补检索，默认最多3轮，可配置；成功后返回正常子问题流程。

核心逻辑是：**先利用已召回证据求解；发现具体信息缺口后才扩展检索，而不是每个子问题都无条件检索。**

这是一种受IRCoT“求解与检索交替进行”思想启发的流程，不等同于原始IRCoT复现。用户需要的是显式子问题/短答案历史和查询种子，不是输出自由形式思维链。

---

## 2. 当前功能与本次改动的对应关系

### 2.1 当前两套功能尚未形成统一在线入口

| 层面 | 已核对的当前功能 | 本次需要改变的内容 |
|---|---|---|
| 论文/旧实验DCD池 | Native10与独立Dense30重排后的Dense10合并去重 | 默认改为Native15＋Dense5，并增加分支硬上限 |
| 当前SEF实验选择器 | 两分支各前5保护，其他合并候选可按SEF分数删除 | Dense整个分支永久不进入SEF；只判定Native未保护且未被Dense覆盖的候选 |
| 核心`HippoRAG.qa` | `_get_qa_passages()`执行图＋Dense合并，未统一接入SEF/逐步QA | 应接入统一的新流水线，而不是只改诊断脚本 |
| `main.py` | 当前参数默认`qa_top_k=5`、`qa_dense_top_k=5`、Dense raw候选20 | 与新正式默认值统一，不能仅改实验YAML |
| SQ01-r1逐步QA | 固定DCF最终上下文，生成2–4子问题，最后追加原问题；每步全context＋全历史 | 保留求解协议；失败后从立即回退改为进入补检索循环 |
| SQ02-native20 | 同一逐步QA，但固定Native20快照 | 保留为历史对照，不把它当新端到端实现 |
| 核心`retrieve_ircot()` | 初次retrieve后调用`reason_step`，用thought继续retrieve，并依靠字符串判断结束 | 不能直接拿来替代本需求；需单独实现结构化失败、单查询种子、双通道5＋5及逐子问题状态 |

### 2.2 重要限制

当前SQ01/SQ02是**冻结候选上的生成重放实验**：只读文本和已有候选，不具备实时新增检索能力。此次需求必须增加真实检索接线，并明确索引、query embedding、PPR、Dense reranker及服务身份。

当前失败回退复用的是实验中冻结的原单次QA答案。这只是实验缓存，不应变成线上必需依赖。新端到端入口必须有不依赖历史答案文件的失败处理方式。

### 2.3 本次相关源码

- `main.py`：CLI参数与默认入口。
- `src/hipporag/utils/config_utils.py`：检索配额、校验及新配置接入。
- `src/hipporag/HippoRAG.py`：`retrieve()`、`dense_passage_retrieval()`、`_get_qa_passages()`、`qa()`及现有`retrieve_ircot()`。
- `src/hipporag/passage_rerank.py`：Dense候选重排与错误处理。
- `experiment/experiment_script/modernbert-sef/sef_selection.py`：当前两分支保护/选择工具。
- `experiment/experiment_script/modernbert-sef/configs/selected_sef_models.yaml`：当前保护、模型和阈值。
- `experiment/experiment_script/diagnosis/SQ01-r1/run_sequential.py`：全context、累计问答、步骤结构化输出的已有实现参考。
- `experiment/experiment_script/diagnosis/SQ02-native20/run_sequential.py`：Native20对照参考。

这些是已确认的接线位置，不表示必须把全部新逻辑堆到同一个类。建议将候选选择、证据累积、子问题求解和失败补检索分别封装，核心入口共享同一实现，实验脚本仅负责编排/评价。

---

## 3. 需求一：初始检索改为Native15＋Dense5，仅Native使用SEF

### 3.1 两个独立候选分支

**Native分支（明确要求）**：

```text
原问题 → HippoRAG2原生检索/PPR → Native Top-K_N
默认K_N=15，最大不超过30
```

**Dense分支（明确要求，沿用既有路线）**：

```text
原问题 → 与全语料passage向量计算相似度
       → raw Dense Top-30
       → bge-reranker-v2-m3
       → Dense Top-K_D
默认K_D=5，最终K_D最大不超过10
```

**Dense raw Top-30不是PPR Top-30。**最终Dense最大10的限制针对交给QA的重排输出，不限制raw候选只能10。建议raw候选窗口保持30，可配置但必须不少于最终Dense数。

Native内部图检索可能按已有算法在某些情况下回退到Dense，应保留并记录其真实检索状态；不能把该回退伪称为执行了PPR。

### 3.2 默认参数与边界

| 参数含义 | 默认 | 约束 | 来源 |
|---|---:|---|---|
| 初始Native输出数 | 15 | 正整数，≤30 | 明确要求 |
| 初始Dense最终输出数 | 5 | 正整数，≤10 | 明确要求；是否允许0作消融待确认 |
| 初始raw Dense候选窗口 | 30 | ≥最终Dense输出数 | 沿用路线的建议默认 |
| Native免过滤前缀 | 5 | 不超过实际Native输出数量 | 保留5＋5的明确要求 |
| Dense免过滤前缀 | 5 | 默认值保留，但整个Dense分支都免过滤 | 明确要求下的兼容解释 |
| 初始SEF模型/阈值 | 当前Dense-SEF／0.009 | 不在此次需求内擅自换模型或调阈值 | 建议保持现状 |

说明：配置名“Dense-SEF”表示分类器使用dense负例训练，**不表示要对Dense检索分支过滤**。新逻辑中，该模型仅用于Native尾部候选。

建议非法配额直接报错，不静默截到上限。示例：Native31、Dense11均应在启动前拒绝。

### 3.3 5＋5保留的准确语义

令：

- `N`：Native Top-K_N；
- `D`：reranked Dense Top-K_D；
- `N_keep`：Native前5；
- `D_keep`：Dense前5。

用户要求保留原有5＋5保护，同时Dense整个分支免过滤。因此新过滤优先级必须是：

1. Native前5：强制保留，不送SEF。
2. Dense全部：强制保留，不送SEF，包括Dense第6–10条。
3. Native其余候选：若该passage也属于Dense分支，同样强制保留，不送SEF。
4. **只有Native尾部且不在Dense分支中的passage**才送SEF。

即：

```text
must_keep = Native前5 ∪ Dense全部
sef_pending = Native尾部 − Dense全部
final_context = must_keep ∪ SEF通过的sef_pending
```

最终按既有“Native优先、Dense新增追加”的合并去重顺序输出，不在此次需求里再引入全局重排。

### 3.4 重叠候选必须Dense保留优先

示例：某段是Native第12名，同时也是Dense第3名。

- 不能因为它在Native尾部，就送SEF删除。
- 其Dense身份意味着必须保留，且分类器不必对它评分。
- 输出只出现一次，但来源元数据保留Native/Dense两个身份及各自排名。

Dense第8名与Native第14名重叠也同理，不受“仅保护Dense前5”的旧语义限制。

### 3.5 数量与上限

- 默认过滤前unique候选数≤15＋5＝20。
- 配置最大过滤前unique候选数≤30＋10＝40。
- 因此旧实验中的全局`≤20`硬检查和合并末尾`[:20]`不能直接用于新最大配置，否则会静默丢候选。
- 最大40是**初始合并池上限**，不是动态补检索后的累计上下文上限。
- 两分支重叠时保护并集小于10属正常，不补齐成固定10。

### 3.6 SEF开关

- 初始`SEF enabled=true`：仅过滤`sef_pending`。
- 初始`SEF enabled=false`：Native和Dense合并池原样保留。
- Dense永久绕过SEF，不再保留可误开启的默认Dense过滤路径。
- 后续补检索不受全局SEF开关影响：其结果一律不做SEF。
- 现有历史实验快照不能因新默认值改变语义，不能重写旧结果或当作新默认配置成绩。

---

## 4. 需求二：逐步问答失败触发查询种子与迭代补检索

### 4.1 保留现有逐步问答主流程

现有策略生成2–4条子问题，最后追加原问题，保证最终回答的是原任务，而不是最后一个中间属性。

第`t`步输入：

```text
原始完整问题 Q
当前子问题 q_t
全部已成功完成问答 H_(t-1)
当前全部上下文 C
```

输出仍为结构化短答案：

```json
{
  "answerable": true,
  "answer": "当前子问题的最小答案值",
  "evidence_ids": ["passage-id"]
}
```

历史答案仅为待核验中间结果，不是金标准。每步可以依据原文识别冲突，不能因为历史已经写入就强行信任。

当前2–4子问题＋最终原问题共3–5个求解步骤；是否以后调整分解数量不属于这两项核心改造，建议暂时保持。

### 4.2 补检索的触发条件

**明确要求**：当前问题不能结合Context All与全部前序问答得到答案时，生成查询种子并补检索。

建议把“不能回答”定义为语义状态：

- 正常结构化输出`answerable=false`；
- 或输出声明证据不足、无法唯一绑定当前目标。

以下不能当作信息缺口直接触发检索：

- HTTP超时/服务不可用；
- JSON结构损坏；
- 输出达到token上限；
- 引用ID不存在；
- 模型身份错误。

这些是协议或运行错误，应记录并停止/按明确技术恢复策略处理，不能通过新检索掩盖。

**重要边界**：模型错误地自信回答`answerable=true`时，本规则不会触发补检索。此需求解决“明确无法回答”，并不自动解决全部错误答案。

### 4.3 每轮只生成一条查询种子

种子生成器输入必须包含：

1. 原始完整问题；
2. 当前失败子问题；
3. 之前全部成功子问题及其答案和引用；
4. 当前全部累计上下文；
5. 此子问题已尝试的种子及各轮新增证据统计；
6. 当前失败的简短结构化原因（若有），不要求输出自由思维链。

生成目标：**一个能检索当前缺失事实的查询句子**，不是最终答案，也不是多个候选query。

建议输出：

```json
{
  "query_seed": "一条自包含、明确实体及目标属性的查询句子"
}
```

约束：

- 显式解析“他、该公司、前者”等指代，使用历史中有依据的实体。
- 保留年份、作品版本、地点等身份限定。
- 不把猜测答案作为已知事实写入查询。
- 可以围绕新证据重写下一轮种子，但每轮仍只有一条。
- 不使用gold答案、gold passage ID、评价器反馈生成种子。

示意：

```text
原问题：电影A的导演在哪里去世？
已完成：电影A的导演是人物B。
失败子问题：人物B在哪里去世？
种子：人物B death place biography
```

建议首版独立调用seed生成器：只有QA失败后才调用，便于归因和计费；也可未来将失败结果与seed合并一次输出，但不能静默更改调用协议。

### 4.4 每轮补检索：Native5＋Dense5，无SEF

每一条种子**同时送入两路检索**：

```text
query_seed → Native/PPR Top-5 ─────────────┐
                                         ├→ 按passage ID去重 → 最多10个结果
query_seed → 全语料Dense Top-30            │
           → 同一reranker → Dense Top-5 ──┘
```

- 两路必须使用同一条种子，不是Native用子问题、Dense用另一个生成query。
- 建议补检索Dense raw窗口仍30，重排最终取5，保持Dense定义一致。
- 补检索Native5和Dense5全部保留，不评分、不调用SEF。
- 即使原问题初始Native/Dense配额配置为其他数，补检索仍默认独立5/5。
- Native5＋Dense5可能重叠，因此最多10条，不保证每轮新增10条。
- 相对于累计上下文已有ID再次去重，可能新增0条。
- 补检索期间不修改封存索引或建立临时第二索引。

### 4.5 证据累积与重试

**建议默认：累积，不替换。**

```text
C_(r+1) = stable_unique(C_r + supplemental_results_r)
```

- 旧段落顺序不变，新段落按本轮Native优先、Dense追加顺序加入末尾。
- 同ID段落只出现一次，来源记录可累计多个seed/轮次/分支。
- 本轮加入的证据不再回头走初始SEF。
- 原始过滤掉的Native段落若被补检索重新找到，也可以重新进入并保留。
- 后续子问题使用更新后的全部上下文，而不回到初始上下文。

每次补检索后，重试**同一个失败子问题**，仍输入完整原问题、全部成功历史和当前全部证据。不能跳到下一个子问题，也不能把失败答案加入成功历史。

成功后：

1. 将当前成功问答加入历史；
2. 保存它实际使用的context快照/版本与证据引用；
3. 进入下一个子问题。

失败后：若尚有轮次，结合新证据生成下一条种子继续；轮次耗尽则进入统一失败策略。

### 4.6 默认3次如何计数

用户明确要求“默认迭代3，可配置”，但未明确范围。

**建议默认解释：每个失败子问题最多3轮补检索，不包括该子问题最初的直接回答尝试。**

```text
初答一次
失败 → seed1 → 补检索1 → 重答1
失败 → seed2 → 补检索2 → 重答2
失败 → seed3 → 补检索3 → 重答3
失败 → 达到上限
```

这意味着同一子问题最多尝试回答4次，而不是总共3次。

建议支持`max_rounds_per_subquestion=0`关闭补检索，保留纯逐步QA作为消融。

**待确认**：若用户希望“每个原始问题总共最多3轮”，应改为全局轮次池，多个子问题共享，不应把两种计数混用。文档建议增加可选全题总轮次上限，避免每步都3轮造成成本增长。

### 4.7 循环退出与异常

明确的正常退出：

- 当前子问题已成功回答；
- 达到配置的补检索轮数；
- 所有步骤完成并得到原问题最终答案。

建议登记的提前停止：

- 规范化后的seed已在本子问题使用过；
- seed为空或格式非法；
- 一轮补检索没有新段落，且重试仍不可回答；
- 触发上下文输入预算或全题调用预算。

不建议仅因“某轮新增0条”就跳过本轮重答：已有证据可能仍足够，先按合同重试，再判断是否继续。

**待确认**：无新增后直接停止还是允许换seed继续剩余轮次。建议首版在同seed重复时停止；无新增但seed不同则允许继续，最多3轮，完整记录浪费轮次，不循环无限尝试。

---

## 5. 端到端状态流程

```text
输入原问题Q
  ↓
初始Native15 + Dense5
  ↓
Native前5及Dense全部免过滤；只过滤Native其余独占候选
  ↓
初始Context All C0
  ↓
生成子问题列表 + 末尾原问题
  ↓
对每个当前子问题q_t：
  用Q + q_t + 成功问答历史H + 当前全部上下文C作答
  ├─成功 → 加入H → 下一子问题
  └─语义不可回答
       ↓
       r=1..max_rescue_rounds
       生成单条seed(Q,q_t,H,C,已尝试seed)
       ↓
       Native5 + 独立Dense5，无SEF
       ↓
       C累积去重更新
       ↓
       重答同一个q_t
       ├─成功 → 加入H → 下一子问题
       └─仍失败 → 下一轮/耗尽退出
  ↓
原问题最终步骤成功 → 返回简短最终答案
否则 → 统一失败/回退策略
```

伪代码：

```python
context = initial_retrieve_and_native_only_filter(original_question)
history = []
questions = decompose(original_question) + [original_question]

for current_question in questions:
    result = answer_step(original_question, current_question, history, context)

    for rescue_round in range(max_rounds_per_subquestion):
        if result.answerable:
            break
        seed = generate_one_seed(original_question, current_question,
                                 history, context, previous_seeds)
        extra = retrieve_native5_dense5(seed, sef_enabled=False)
        context = merge_by_passage_id(context, extra)
        result = answer_step(original_question, current_question, history, context)

    if not result.answerable:
        return handle_unresolved_question(original_question, history, context)
    history.append(successful_qa_record(current_question, result))

return history[-1].answer
```

伪代码省略了协议错误、重复seed、预算及持久化检查；实现不能省略这些检查。

---

## 6. 上下文与调用预算

### 6.1 初始配额不等于累计预算

初始默认≤20段；每轮补检索最多10个unique结果。若每个求解步骤最多3轮、共5步骤：

- 默认理论最大段落数≤20＋5×3×10＝170；
- 最大初始配置时≤40＋5×3×10＝190。

这是不考虑重叠的数量上界，未必在模型窗口内。**不能把旧`context_max_passages=20`直接套到累积池，也不能无提示截掉后续段落。**

### 6.2 Context All的准确含义

建议定义为“当前证据池中全部段落＋全部成功历史”，不是全部语料。

用户要求Context All，应优先保持不截断语义；因此当其超过模型窗口，应：

- 在请求前检测完整messages输入token及输出预留；
- 记录`context_budget_exhausted`并停止扩展/采取获确认的失败策略；
- 不静默只取前K段、不擅自摘要或压缩。

**待确认**：是否接受设置段落数上限或token预算淘汰策略。建议首版不引入额外压缩，以免同时改变生成、检索和证据删除三个因素。

### 6.3 调用上界示例

若共`T`个求解步骤，每步最多`R`轮，seed独立调用，则QA及seed调用最多：

```text
1次问题分解 + T次初答 + T×R次seed + T×R次重答
= 1 + T×(1 + 2R)
```

`T=5,R=3`时最多36次生成类调用，另有初始/补检索的embedding、图内必要调用、reranker及初始SEF成本。

该上界不包含获明确登记的格式恢复或最终fallback。建议分别限制每组件token、每题总补检索轮次与总调用预算，不使用无限重试。

---

## 7. 失败、回退与历史一致性

### 7.1 轮次耗尽后的处理（待确认）

可选策略：

- A：输出结构化不可回答/Unknown，保留失败步骤与证据。
- B：用原问题＋当前累计上下文做一次受限单次QA，再返回结果。
- C：回退初始证据上的单次QA答案（仅若线上已经真实执行并缓存过）。

建议首版采用B并明确计为fallback；若B也不可回答，返回Unknown。不能直接依赖SQ01/SQ02冻结答案文件作为生产能力。

最终fallback不能按gold比较后选更好的答案；逐步链失败必须保留真实状态，不能因为fallback答对就算补检索成功。

### 7.2 新证据与历史答案冲突

历史是模型生成结果，新证据可能揭示早期绑定错误。建议首版：

- 后续步骤明确检查冲突并报告，不强行服从历史；
- 不允许隐式修改历史列表；
- 若需要修正已完成子问题，写显式`history_revision`记录；其依赖的后续答案是否重算必须另定策略。

本需求没有明确要求全历史回溯重算，建议暂不实现无限回溯；优先把冲突单独记录并进入受限fallback。

---

## 8. 配置草案（字段名为建议，不是现有API承诺）

```yaml
retrieval:
  initial:
    native_top_k: 15          # 1..30
    dense_candidate_top_k: 30
    dense_top_k: 5            # 1..10；消融是否允许0待确认
  selection:
    native_keep_top_k: 5
    dense_keep_top_k: 5       # 兼容原5+5；Dense永久全保留，不能作为过滤上限
    filter_native_tail: true
    filter_dense: false      # 新协议下强制false，不允许静默改true
    dense_membership_overrides_native_filter: true
    sef_threshold: 0.009

reasoning:
  enabled: true
  use_all_context: true
  history: all_successful_qa
  append_original_question_as_final_step: true
  thinking: false

rescue:
  enabled: true
  max_rounds_per_subquestion: 3
  max_rounds_per_question: null       # 可选总预算，待确认
  seed_count_per_round: 1
  native_top_k: 5
  dense_candidate_top_k: 30
  dense_top_k: 5
  sef_enabled: false
  accumulate_evidence: true
  retry_same_subquestion: true
  duplicate_seed_policy: stop
  no_new_evidence_policy: retry_then_allow_new_seed_within_budget
  unresolved_policy: final_single_qa_then_unknown  # 建议默认，待确认
```

同一配置需要统一映射到核心API、CLI、实验runner，避免main参数与实验YAML不同；`native_top_k`不应误绑定到图内部检索的所有候选/事实预算。

---

## 9. 源码整合范围与非目标

### 9.1 应整合的能力

1. 统一初始/补检索双通道函数，参数显式区分`initial`和`rescue`。
2. 原生检索与Dense向量检索保留独立来源和排名，Dense重排错误不静默换成另一个方法。
3. 修改SEF的待评分集合，确保所有Dense和所有rescue来源绕过过滤。
4. 证据池按ID去重，保存首次加入和多次召回provenance，不只用文本做身份。
5. 将逐步QA从诊断重放脚本提取到可在线调用的共享模块。
6. 增加单seed生成、循环状态机、上下文预算和失败回退。
7. 核心入口、main、配置、日志和测试统一，实验runner不再复制一份独立算法。
8. 在线每个问题独立状态；同一数据集共享只读索引，不为每个worker重复加载。

### 9.2 本轮不自动包含

- 重训练SEF或更换embedding/reranker/QA模型。
- 重建/修改共享索引。
- 打开thinking或输出自由思维链。
- 使用gold答案、测试反馈或人工正确路径生成查询。
- 恢复已删除的hold排序方案。
- 引入新的证据压缩、全局重排、训练式查询生成。
- 根据开发中的均值提升直接改论文主表或宣称新模块有效。

---

## 10. 日志、指标与验收要求

### 10.1 每题必须保存

- 初始Native/Dense/raw Dense IDs及各自排名；SEF待评分/保护/保留/删除IDs。
- Dense及rescue绕过SEF的明确标记。
- 初始上下文和每轮累计上下文的ID、有序文本hash、context版本。
- 分解问题、每步成功历史、answerable、answer、引用IDs。
- 失败步骤、每轮seed、seed规范化hash、检索结果、重复/新增数量。
- 本轮重答结果及下一轮/停止原因；补检索成功、耗尽和fallback单独计数。
- 模型身份/提示hash/全部调用usage/时延/输出finish_reason。
- 每个成功item原子落盘，resume从canonical首ID扫描，仅复用契约一致成功项。

### 10.2 必须区分的指标

- 答案EM/F1及配对不确定性。
- 初始证据ER/FCR与最终累计证据ER/FCR，不混作同一阶段。
- 原问题gold下Recall@1/2/5、coverage/full5；子问题无人工gold时不伪造其准确率。
- 逐步完成率、补检索触发率、补检索后恢复率、耗尽率、fallback率。
- 每题seed/检索/QA/SEF/reranker调用、累计token和wall time。
- 最终证据包含全部gold仍失败的样本；无新增补检索、重复seed等无效成本。

### 10.3 功能验收用例

1. 默认Native15＋Dense5，过滤前unique≤20，Dense0次SEF评分。
2. Native30＋Dense10可运行，不能被旧20段截断；Native31/Dense11启动拒绝。
3. Native第12名且Dense第8名的重叠候选强制保留、只出现一次、0次SEF评分。
4. Native前5免评分，Native尾部独占候选才评分；SEF关闭时全部保留。
5. 首次子问题答出时0次seed、0次补检索。
6. 子问题失败生成1条seed，使用同seed执行Native5＋Dense5，全部绕过SEF。
7. 补检索后成功，历史仅加入成功QA，下一子问题看到累计全部context。
8. 连续失败默认最多3轮补检索，初答另计；不能无限循环。
9. 补检索命中旧段落，去重但保留来源；初始被SEF删的段落可通过rescue重新进入。
10. seed重复、无新证据、超预算、HTTP失败分别记录，不混成答案错误。
11. 最终原问题步骤失败也能按同协议补检索（建议默认），不会误输出中间答案。
12. 所有运行路径不读取gold；评分器在运行结束后读取。

### 10.4 验证顺序

需求确认后再源码冻结、单测、1题接线→10题质量→100题审计；全量另获授权。

建议最小消融：

| 条件 | 初始检索/过滤 | 生成 | 补检索 |
|---|---|---|---|
| A | 新15＋5、仅Native SEF | 单次QA | 无 |
| B | 同A | 逐步QA | 无 |
| C | 同A | 逐步QA | 失败时5＋5、无SEF、默认3轮 |

先用A/B/C区分生成和补检索收益；如需独立证明15＋5配额收益，再补旧10＋10对照，不在一个总差值里同时归因全部模块。

---

## 11. 编码前需要用户确认的关键点

1. **3轮的范围**：是否接受“每个失败子问题最多3轮，初答不计入”？还是每个原始问题总共3轮？
2. **Dense全保留**：Dense配额调到6–10时，是否确认第6–10也永久免SEF？本文按用户“移除Dense过滤”理解为是。
3. **累计证据**：是否确认补检索结果累积到同一context，后续所有子问题也使用，不替换初始证据？
4. **最终原问题**：是否继续追加原问题作为最终步骤，并允许该步骤同样触发补检索？本文建议是。
5. **耗尽回退**：采用“原问题＋累计上下文单次QA→仍不可回答则Unknown”，还是直接Unknown？
6. **上下文超窗口**：是否接受首版不静默裁剪，超预算就停止补检索并回退？若需淘汰/压缩，需另外明确规则。
7. **无新证据**：是否允许换一条不同seed继续剩余轮次，重复seed则停止？
8. **配额0值**：是否允许Native或Dense为0来做消融？正式默认仍15/5，非零上限30/10。

除上述边界外，我对两项核心需求的理解是明确的：**初始只过滤Native尾部，Dense全保留；逐步QA在具体子问题不可回答时，用单seed触发无SEF的双通道补检索，补证据后重答该子问题，并在有限轮次内推进。**
