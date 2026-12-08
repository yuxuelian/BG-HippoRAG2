#!/usr/bin/env python3
"""Extract offline-only official Gold sidecars, in exactly the input query order."""
import argparse
import json

from sample_datasets import DEFAULT_INPUT_DIR, DEFAULT_OUTPUT_DIR, DATASET_NAMES
from sample_datasets import load_source, to_list, write_jsonl


def plain(value):
    if hasattr(value, "tolist"):
        return plain(value.tolist())
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    return value


def extract(query, source, dataset):
    if query["question"] != source["question"]:
        raise ValueError(f"Question mismatch: {query['id']}")
    contexts = query["contexts"]
    facts, paragraph_indices, sentences, chain = None, None, [], []
    if dataset == "musique":
        paragraphs = source["paragraphs"]
        expected = [{"title": p["title"], "text": p["paragraph_text"]} for p in paragraphs]
        if contexts != expected:
            raise ValueError(f"Context mismatch: {query['id']}")
        paragraph_indices = [i for i, p in enumerate(paragraphs) if p["is_supporting"]]
        selected = paragraph_indices
        chain = [{"decomposition_id": s["id"], "paragraph_index": s["paragraph_support_idx"],
                  "subquestion": s["question"], "subanswer": s["answer"]}
                 for s in source["question_decomposition"]]
        if any(s["paragraph_index"] not in selected for s in chain):
            raise ValueError(f"Decomposition/support mismatch: {query['id']}")
    else:
        raw_context = source["context"]
        if isinstance(raw_context, str):
            raw_context = json.loads(raw_context)
        if dataset == "hotpotqa":
            raw_context = list(zip(to_list(raw_context["title"]), to_list(raw_context["sentences"])))
        from sample_datasets import join_sentences
        expected = [{"title": title, "text": join_sentences(sents)} for title, sents in raw_context]
        if contexts != expected:
            raise ValueError(f"Context mismatch: {query['id']}")
        facts = plain(source["supporting_facts"])
        if isinstance(facts, str):
            facts = json.loads(facts)
        pairs = list(zip(facts["title"], facts["sent_id"])) if isinstance(facts, dict) else facts
        for title, sentence_index in pairs:
            matches = [i for i, c in enumerate(contexts) if c["title"] == title]
            if len(matches) != 1:
                raise ValueError(f"Ambiguous/missing support title: {query['id']} {title}")
            index = matches[0]
            if not 0 <= sentence_index < len(raw_context[index][1]):
                raise ValueError(f"Invalid support sentence: {query['id']}")
            sentences.append({"context_index": index, "title": title, "sentence_index": sentence_index})
        selected = sorted({s["context_index"] for s in sentences})
        if dataset == "two_wiki":
            chain = plain(source.get("evidences", []))
            if isinstance(chain, str):
                chain = json.loads(chain)
    if not selected:
        raise ValueError(f"No official evidence: {query['id']}")
    gold = {
        "status": "ok", "selected_indices": selected,
        "evidence": [{"context_index": i, **contexts[i]} for i in selected],
        "confidence": 1.0, "reason": "official original dataset evidence; no LLM annotation",
        "annotator": "original_dataset", "model": None,
        "mapping_version": "official-original-evidence-v1", "label_type": "official_original_evidence",
        "supporting_facts": facts, "paragraph_support_indices": paragraph_indices,
        "supporting_sentences": sentences, "evidence_chain": chain,
        "answerable": bool(source.get("answerable", True)),
    }
    # Match the existing sidecar contract; do not feed this file to runtime models.
    return {"id": query["id"], "question": query["question"], "answers": query["answers"],
            "contexts": contexts, "gold_evidence": gold}


def main():
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--query-dirs", type=Path, nargs="+", default=[
        DEFAULT_OUTPUT_DIR / "experiment_dataset", DEFAULT_OUTPUT_DIR / "experiment2_dataset"])
    args = parser.parse_args()
    for dataset in DATASET_NAMES:
        sources = load_source(args.source_dir, dataset)
        by_id = {r.get("id", r.get("_id")): r for r in sources}
        if len(by_id) != len(sources):
            raise ValueError(f"Duplicate source IDs: {dataset}")
        for directory in args.query_dirs:
            with (directory / f"{dataset}.jsonl").open(encoding="utf-8") as handle:
                queries = [json.loads(line) for line in handle if line.strip()]
            rows = [extract(q, by_id[q["id"]], dataset) for q in queries]
            destination = directory / f"{dataset}.official_gold_evidence.jsonl"
            write_jsonl(rows, destination)
            print(f"wrote {len(rows)} official evidence rows to {destination}")


if __name__ == "__main__":
    main()
