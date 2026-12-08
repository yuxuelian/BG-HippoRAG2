<div align="center">

# BG-HippoRAG2

### Selective Post-hoc Repair for Multi-hop Question Answering with HippoRAG2

**Bridge-Guided HippoRAG2**

Bing Wang · Kaibo Wang · Xingpeng Zhang<br>
School of Computer Science and Software Engineering, Southwest Petroleum University

[![Python](https://img.shields.io/badge/Python-%3E%3D3.10-blue.svg)](https://www.python.org/)
[![Base](https://img.shields.io/badge/Built%20on-HippoRAG2-2ea44f.svg)](https://github.com/OSU-NLP-Group/HippoRAG)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[简体中文](README.md) | **English**

</div>

---

## 📖 Overview

**BG-HippoRAG2** is a selective post-hoc repair method for multi-hop question answering. Built on HippoRAG2, it first generates an answer and checks it for evidence-related risks. Only high-risk questions enter repair: the method locates a missing dependency, retrieves bridge evidence, and verifies the resulting answer. It reuses the native graph retriever without modifying the underlying knowledge-graph index.

The method centers on **Evidence-Gated Repair (EGR)** and also studies **Dense Candidate Supplementation (DCS)** for initial evidence coverage. In the paper's ablations, EGR is the main driver of accuracy gains; the marginal EM gain of DCS over EGR-only is not statistically significant on any of the three main evaluation sets.

> **Reproduction status:** The results below are reported by the supplied manuscript and have not been independently verified against the current repository. The experiment workflow is being restarted, and sample manifests and index provenance still require verification. Read the [experiment notes](experiment/README.md) before running it; the current scripts should not be treated as a one-command reproduction of the paper.

## 🏗️ Method

1. **Initial retrieval and answer:** Keep the native HippoRAG2 top-5 passages. DCS appends unseen dense-retrieved, reranked passages before the initial answer is generated.
2. **Evidence gate:** Route empty answers, refusals, answer-type mismatches, and answers lacking lexical support in the context to repair. Otherwise, return the initial answer.
3. **Bridge retrieval:** Find the earliest unresolved dependency in the subquestion chain, turn known and missing facts into a retrieval seed, and use the native retriever to add unseen passages.
4. **Evidence-constrained verification:** Check entity bindings, relations, and supporting quotations. Accept changes only when the constraints are met; retain the repair-stage original candidate if verification or protocol parsing fails.

### Main paper settings

| Component | Setting |
|---|---|
| Native graph retrieval | Ranking depth 20; initial top-5 passages |
| DCS | BGE-M3 dense top-30, reranked top-5, appended after deduplication |
| Bridge retrieval | Add up to 3 unseen passages per round from native top-30; at most number of subquestions + 2 rounds |
| Generator | `cyankiwi/Qwen3.5-9B-AWQ-4bit` |
| Embedding / reranking | `BAAI/bge-m3` / `BAAI/bge-reranker-v2-m3` |
| Serving | vLLM 0.31.0; temperature=0, thinking mode disabled |

## 📊 Paper Results

The main evaluation uses 1,000 questions each from HotpotQA, 2WikiMultiHopQA, and MuSiQue. Methods share a model stack and closed corpus, and their final deduplicated passage counts are aligned per question to **K<sub>q</sub>**; this is not enforced equal-token truncation. EM and token F1 are percentages.

| Method | HotpotQA EM / F1 | 2Wiki EM / F1 | MuSiQue EM / F1 |
|---|---:|---:|---:|
| HippoRAG2 (Match) | 57.80 / 73.61 | 60.20 / 67.45 | 30.50 / 38.32 |
| PropRAG | 51.40 / 67.31 | 54.70 / 63.53 | 28.10 / 38.91 |
| SDRAG | 52.20 / 67.66 | 57.60 / 65.10 | 26.20 / 35.10 |
| S2G-RAG | 60.80 / 76.96 | 59.80 / 67.04 | 40.70 / 51.95 |
| **BG-HippoRAG2** | **63.10 / 79.13** | **66.00 / 74.58** | **42.30 / 52.62** |

- Against HippoRAG2 (Match), EM increases by **5.30, 5.80, and 11.80 percentage points**, respectively; all paired bootstrap confidence intervals are above zero.
- Against S2G-RAG, only the 2Wiki EM improvement survives Holm correction. The HotpotQA and MuSiQue improvements are point estimates that do not survive that correction.
- Online LLM calls per 1% EM decrease by **48%–56%** versus S2G-RAG and **65%–73%** versus SDRAG. These are not equivalent reductions in total tokens or latency; on MuSiQue, BG-HippoRAG2 uses more tokens per 1% EM than S2G-RAG.
- In the paper's independent evaluation, another 1,000 questions per dataset and a local Qwen decomposer yield EM gains over Match of 6.10, 8.40, and 9.90 percentage points.

## 🚀 Installation and Usage

### Environment

The repository package requires Python 3.10 or later. This installs the **current source**; the paper's vLLM version differs from the repository's optional dependency, so the commands do not constitute a locked paper environment.

```bash
git clone https://github.com/yuxuelian/BG-HippoRAG2.git
cd BG-HippoRAG2
conda create -n bg-hipporag2 python=3.10 -y
conda activate bg-hipporag2
pip install -e .
```

Prepare model weights and services for generation, embeddings, and reranking separately. Service ports, model identities, and indexes must match the experiment configuration. Set credentials as required by the provider when using external APIs; do not commit secrets.

### Data and entry points

- [`reproduce/dataset/`](reproduce/dataset/) contains example and dataset JSON files; see [`sample.json`](reproduce/dataset/sample.json) and [`sample_corpus.json`](reproduce/dataset/sample_corpus.json) for formats. These files are not automatically the paper's fixed samples and closed corpora.
- [`main.py`](main.py) is the upstream HippoRAG indexing and QA entry point, **not the complete BG-HippoRAG2 repair workflow**. Run `python main.py --help` for its options.
- [`experiment/experiment_script/sder_rag/`](experiment/experiment_script/sder_rag/) contains experiment, evaluation, and related workflow scripts. Check local paths, services, and index configuration before use.
- See [`experiment/README.md`](experiment/README.md) for the current reproduction status and limitations, and [`docs/`](docs/) for research records.

## 📁 Repository Structure

```text
├── main.py                         # upstream HippoRAG entry point
├── src/hipporag/                   # graph retrieval, model interfaces, prompts, evaluation
├── experiment/
│   ├── README.md                   # experiment status and outstanding checks
│   └── experiment_script/sder_rag/ # experiment and evaluation scripts
├── reproduce/dataset/              # example and dataset JSON files
├── examples/                       # upstream model-service examples
├── tests/                          # unit and integration tests
└── docs/                           # experiment records
```

## 📝 Citation

The paper is currently a manuscript; update this citation when publication details are available.

```bibtex
@unpublished{wang_bghipporag2,
  title  = {基于HippoRAG2的多跳问答选择性后验修复},
  author = {Wang, Bing and Wang, Kaibo and Zhang, Xingpeng},
  note   = {Manuscript}
}
```

## 🙏 Acknowledgements and Contact

This project builds on [HippoRAG](https://github.com/OSU-NLP-Group/HippoRAG). We thank its authors and the contributors to vLLM, BGE, and the evaluation datasets.

Corresponding author: Kaibo Wang, [kaibo0710@163.com](mailto:kaibo0710@163.com).
