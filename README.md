<div align="center">

# BG-HippoRAG2

### 基于 HippoRAG2 的多跳问答选择性后验修复

**Bridge-Guided HippoRAG2**

Bing Wang · Kaibo Wang · Xingpeng Zhang<br>
西南石油大学计算机与软件学院

[![Python](https://img.shields.io/badge/Python-%3E%3D3.10-blue.svg)](https://www.python.org/)
[![Base](https://img.shields.io/badge/Built%20on-HippoRAG2-2ea44f.svg)](https://github.com/OSU-NLP-Group/HippoRAG)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**简体中文** | [English](README_en.md)

</div>

---

## 📖 简介

**BG-HippoRAG2** 是一种面向多跳问答的选择性后验修复方法。它基于 HippoRAG2 先生成初始答案，再判断答案是否存在证据风险；仅对高风险问题定位推理链中的缺失依赖，通过桥接查询补充证据并校验答案。该方法复用原生图检索器，不修改底层知识图谱索引。

方法以**证据门控修复（Evidence-Gated Repair，EGR）**为核心，并探索**稠密候选补充（Dense Candidate Supplementation，DCS）**对初始证据覆盖的作用。论文消融表明，准确率提升主要来自 EGR；DCS 相对 EGR-only 的 EM 边际增益在三个主评测集上均未达到统计显著。

> **复现状态：**下方数值来自所提供的论文手稿，不表示当前仓库已完成对这些结果的独立复核。仓库中的实验流程正在重启，样本清单与索引来源仍需核验；请先阅读 [实验说明](experiment/README.md)，不要将现有脚本直接视为论文结果的一键复现流程。

## 🏗️ 方法概览

1. **初始检索与回答**：保留 HippoRAG2 原生 Top-5 段落；DCS 将稠密召回并重排后的未见段落追加到上下文末尾，生成初始答案。
2. **证据门控**：依据空答案、拒答、答案类型不一致以及答案与上下文的词面支持情况，选择是否进入修复。未触发的样本直接返回初始答案。
3. **桥接补证**：沿子问题依赖链定位最早未解依赖，将已知事实与缺失事实转化为检索种子，复用原生检索器补充未见段落。
4. **证据约束校验**：检查实体绑定、关系和引句支持；只有满足约束的修改才被采纳，校验或协议解析失败时保留修复阶段的原候选答案。

### 论文主要设置

| 项目 | 设置 |
|---|---|
| 原生图检索 | 底层排序深度 20，初始取 Top-5 |
| DCS | BGE-M3 稠密召回 Top-30，重排取 Top-5，去重后尾部追加 |
| 桥接检索 | 原生 Top-30 中每轮追加最多 3 条未见段落；最多子问题数 + 2 轮 |
| 生成模型 | `cyankiwi/Qwen3.5-9B-AWQ-4bit` |
| 嵌入 / 重排 | `BAAI/bge-m3` / `BAAI/bge-reranker-v2-m3` |
| 部署 | vLLM 0.31.0；temperature=0，关闭思考模式 |

## 📊 论文结果

主实验在 HotpotQA、2WikiMultiHopQA 和 MuSiQue 各 1,000 题上进行。各方法使用统一模型栈和封闭语料，并按问题对齐最终去重段落数 **K<sub>q</sub>**；这不是强制等 Token 截断。表中 EM 和 Token F1 均为百分比。

| 方法 | HotpotQA EM / F1 | 2Wiki EM / F1 | MuSiQue EM / F1 |
|---|---:|---:|---:|
| HippoRAG2 (Match) | 57.80 / 73.61 | 60.20 / 67.45 | 30.50 / 38.32 |
| PropRAG | 51.40 / 67.31 | 54.70 / 63.53 | 28.10 / 38.91 |
| SDRAG | 52.20 / 67.66 | 57.60 / 65.10 | 26.20 / 35.10 |
| S2G-RAG | 60.80 / 76.96 | 59.80 / 67.04 | 40.70 / 51.95 |
| **BG-HippoRAG2** | **63.10 / 79.13** | **66.00 / 74.58** | **42.30 / 52.62** |

- 相比 HippoRAG2 (Match)，EM 分别提高 **5.30、5.80、11.80 个百分点**，配对 Bootstrap 置信区间均高于零。
- 相比 S2G-RAG，仅 2Wiki 的 EM 优势通过 Holm 多重比较校正；HotpotQA 与 MuSiQue 的优势是点估计，未通过该校正。
- 相比 S2G-RAG 和 SDRAG，每 1% EM 的在线 LLM 调用数分别降低 **48%–56%** 和 **65%–73%**。这不是总 Token 或时延的同幅下降；MuSiQue 上 BG-HippoRAG2 的 Tokens/1%EM 高于 S2G-RAG。
- 独立样本实验每集另取 1,000 题，并将子问题分解器换成本地 Qwen；论文报告的完整方法相对 Match 的 EM 增益分别为 6.10、8.40、9.90 个百分点。

## 🚀 安装与使用

### 环境

仓库包要求 Python 3.10 或以上。以下安装的是**当前源码**；论文使用的 vLLM 版本与仓库可选依赖不完全相同，请勿将该安装命令视为论文环境的完整锁定配置。

```bash
git clone https://github.com/yuxuelian/BG-HippoRAG2.git
cd BG-HippoRAG2
conda create -n bg-hipporag2 python=3.10 -y
conda activate bg-hipporag2
pip install -e .
```

论文中的生成、嵌入和重排模型需要分别准备服务及模型权重；实际端口、模型身份和索引必须与实验配置一致。使用外部 API 时按服务商要求设置凭据，不要将密钥写入仓库。

### 数据与入口

- [`reproduce/dataset/`](reproduce/dataset/) 包含示例及数据集 JSON；数据格式参考 [`sample.json`](reproduce/dataset/sample.json) 和 [`sample_corpus.json`](reproduce/dataset/sample_corpus.json)。这些文件不自动等同于论文固定样本和封闭语料。
- [`main.py`](main.py) 是上游 HippoRAG 的索引和问答入口，**不是 BG-HippoRAG2 完整修复流程**。可用 `python main.py --help` 查看参数。
- [`experiment/experiment_script/sder_rag/`](experiment/experiment_script/sder_rag/) 包含实验、评估及相关流程脚本；使用前请核查脚本中的本机路径、服务和索引配置。
- 当前复现进度及限制见 [`experiment/README.md`](experiment/README.md)；研究记录见 [`docs/`](docs/)。

## 📁 项目结构

```text
├── main.py                         # 上游 HippoRAG 入口
├── src/hipporag/                   # 图检索、模型接口、提示词与评估
├── experiment/
│   ├── README.md                   # 实验状态与待核验事项
│   └── experiment_script/sder_rag/ # 实验流程及评估脚本
├── reproduce/dataset/              # 示例和数据集 JSON
├── examples/                       # 上游模型服务使用示例
├── tests/                          # 单元和集成测试
└── docs/                           # 实验记录
```

## 📝 引用

论文目前以手稿形式提供；正式发表信息确定后请更新引用。

```bibtex
@unpublished{wang_bghipporag2,
  title  = {基于HippoRAG2的多跳问答选择性后验修复},
  author = {Wang, Bing and Wang, Kaibo and Zhang, Xingpeng},
  note   = {Manuscript}
}
```

## 🙏 致谢与联系

本项目基于 [HippoRAG](https://github.com/OSU-NLP-Group/HippoRAG) 开发，感谢其作者，以及 vLLM、BGE 和各评测数据集的贡献者。

通讯作者：Kaibo Wang，[kaibo0710@163.com](mailto:kaibo0710@163.com)。
