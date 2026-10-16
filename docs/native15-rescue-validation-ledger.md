# Native15/Dense5在线补检索验证台账

## 版本与边界
实现9a8405c，NR01 runner b0faeea；真实在线封存索引、非冻结候选QA重放。旧结果/共享数据索引不改。
首次SEF服务环境Transformers4.57不支持checkpoint TokenizersBackend，换兼容flagembedding5.14独立服务，同权重step1742、GPU1、lazy/idle120、batch10/wait100ms；未改QA服务或模型参数。
NR01 Hotpot100中出现模型虚构引用ID，core schema缺枚举，a808786加入每次context动态enum，新NR01-r1同首题重启；r1拒答附带有效引用被过严规则拒，b5b1858允许answerable=false/answer=null带有效context引用（不进成功历史），NR01-r2再次同首题重启。旧失败不并入质量指标。19项新pipeline单测通过，实际协议失败保存。无test gold调参。

## 正式本轮条件
NR01-r2源experiment/experiment_script/diagnosis/NR01-r2；输出experiment/experiment_results/diagnosis/NR01-r2。初始Native15+全语料Dense30 rerank5、Native前5/Dense全部免过滤，仅Native独占尾部SEF .009。相同初始池对rescue0/rescue3；QA非thinking结构化短答案/seed，model Qwen3.5-9B-AWQ-4bit loopback9999、精确tokenizer12030；SEF12003、embedding12001、rerank12002。全部原文累计，无新SEF评分rescue段落。
每数据集1个read-only HippoRAG共享实例，workers5，三集串行canonical1/10/100。索引以原producer身份加载后runtime recognition/QA切当前模型；不更新seal，该provenance限制保留。原question-only计划/回答若完整payload相同仅本实验缓存复用，非根据gold选结果。Gold仅runtime全部完成后评分。

## 三集100结果（rescue3 vs rescue0）

| 数据集 | rescue0 EM/F1 | rescue3 EM/F1 | ER初→末 | FCR初→末 | 轮数 | 触发题/逐步完成恢复 |
|---|---|---|---|---|---|---|
| Hotpot | 61/75.1119 | 63/75.9405 | 95.5→96.5 | 92→94 | 26 | 21/4 |
| 2Wiki | 60/65.6349 | 60/65.6349 | 96.75→98.5 | 91→95 | 36 | 29/4 |
| MuSiQue | 15/24.0781 | 21/29.0781 | 72.333→82.333 | 41→57 | 90 | 57/8 |

所有集100/100，失败/重复0，运行前缀成功结果复用、未偏移样本；Dense与SEF scored IDs不交、累计context包含initial、history引用均属于当时context、rescue日志SEF=false通过。新增unique passage H100/W132/M411，对应新增gold2/5/30。
Hotpot净EM+2题，2Wiki2修正/2退化相抵，MuSiQue6修正/0EM退化。MuSiQue新增完整链16题组贡献+6EM/+5.5pp F1，仍不完整组-0.5pp F1，说明本轮收益主要来自补链；不能作完全因果保证。
统计10000 paired bootstrap seed42；EM/FCR exact McNemar/binomial、F1/ER Wilcoxon，各指标跨三集Holm。F1 CI H[-1.943,4.4]、W[-4,4]、M[1,10]；M F1 raw p=.0280，Holm=.0841，EM raw=.03125/Holm=.09375。因此答案指标不宣称校正后显著；MuSiQue FCR Holm9.16e-5/ER1.86e-5为正向证据。

## 成本、失败模式及解释
实际1698 unique生成请求、152 rescue双通道检索请求；生成token4,964,250（prompt4,880,438/output83,812），不包含graph recognition/embedding/reranker/SEF全部GPU成本，不称端到端总费用。A/B相同payload实验缓存复用须单列，不作为部署免费能力。
rescue3 fallback H18/W31/M57；重复seed停止H17/W22/M41，plan无效H1/W5/M8，context8000预算耗尽W4/M2，M6轮次耗尽。大部分问题未实际用满3轮，因为seed重复提前退出；不改规则让其跑满。
只触发不可回答，不处理自信错误；错误历史实体可能引导错误seed。已有正确答案也可能被新增干扰改成Unknown。2Wiki新增4完整链仅净1题EM收益，被原完整题净损失1题抵消。当前高ER/FCR不能自动保证答案收益。
本轮baseline绝对分数（尤其MuSiQue）低于之前不同QA协议实验，不能拿补检索增量掩盖；本配对只解释在当前新15+5与结构化求解下的增益，初始配额/SEF策略还缺独立消融。

## 交付与决定
REPORT.md/audit.json、PAIRED_STATISTICS.md/paired-statistics.json已保存NR01-r2；逐题种子/累计context/QA历史/原始响应全部保留。selection=hold，未更新论文、未full或promote。
推荐进一步验证，特别MuSiQue补链信号；全量1000需要用户明确确认范围。当前“继续”只完成已获授权门禁与离线审计，不默认为full许可。
