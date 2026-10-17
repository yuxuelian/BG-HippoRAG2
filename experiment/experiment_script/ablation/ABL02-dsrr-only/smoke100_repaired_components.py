#!/usr/bin/env python3
"""HotpotQA fixed-prefix 2³ component ablation for repaired SequentialRescue.

Each arm uses one of the already sealed historical initial-context snapshots.
Runtime receives only id/question/offline decomposition/context and local services;
Gold is loaded only after all eight arms have completed.
"""
import argparse
import hashlib
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml

from hipporag import HippoRAG
from hipporag.evaluation.qa_eval import QAExactMatch, QAF1Score
from hipporag.line_qa_protocol import ANSWER_INSTRUCTION, parse_answer
from hipporag.llm.openai_gpt import CacheOpenAI
from hipporag.qa_rescue import Passage, RescueSettings, SequentialRescue, merge_passages
from hipporag.qa_rescue_adapter import HippoRescueAdapter
from hipporag.thinking_config import component_generation_body
from hipporag.utils.config_utils import BaseConfig
from runner_support import load_runtime_items, parse_sealed_index_config, resolve_paths

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "SEF").is_dir())
OWNER = ROOT / "experiment/experiment_results/ablation/ABL02-dsrr-only"
OUT = OWNER / "repaired-components-smoke100-v3-direct-first"
# C/D/S bit order: C=0 fixed (no other module), D=DCD, S=SEF, R=DSRR.
ARM_CONTEXTS = {
    "C000": "C001", "C001": "C001",
    "C100": "C101", "C101": "C101",
    "C010": "C011", "C011": "C011",
    "C110": "C111", "C111": "C111",
}
DSRR_ARMS = {"C001", "C101", "C011", "C111"}


def now():
    return datetime.now(timezone.utc).isoformat()


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    tmp.replace(path)


def gold_evidence():
    output = {}
    path = ROOT / "experiment/shared/00_1000_query/hotpotqa.official_gold_evidence.jsonl"
    for row in map(json.loads, path.read_text(encoding="utf8").splitlines()):
        evidence = row.get("gold_evidence") or row["official_evidence"]
        output[row["id"]] = {
            "chunk-" + hashlib.md5((item["title"] + "\n" + item["text"]).encode()).hexdigest()
            for item in evidence["evidence"]
        }
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    if args.workers != 5:
        raise ValueError("This registered smoke-100 topology requires --workers=5")

    model_cfg = yaml.safe_load(
        (ROOT / "experiment/shared/common_config/common_config.yaml").read_text(encoding="utf8")
    )["model"]["generate_llm"]
    body = component_generation_body(model_cfg["extra_body"], "QA")
    if model_cfg["chat_model"] != "Qwen3.5-9B-AWQ-4bit" or not model_cfg["api_base"].startswith("http://127.0.0.1:"):
        raise ValueError("Expected local configured Qwen QA service")
    if body["enable_thinking"]:
        raise ValueError("This comparison requires configured QA thinking=false")

    paths = resolve_paths("hotpotqa")
    rows = load_runtime_items(paths["queries"], 100)
    old_root = OWNER / "old-dsrr-full/hotpotqa"
    plans_root = OWNER / "decomposed-questions/items/hotpotqa"
    prepared = {}
    for row in rows:
        contexts = {}
        for old_arm in sorted(set(ARM_CONTEXTS.values())):
            source = load(old_root / old_arm / "items" / f"{row['id']}.json")
            if source["status"] != "success" or source["query_id"] != row["id"] or source["question"] != row["question"]:
                raise ValueError(f"Historical context identity mismatch: {old_arm}/{row['id']}")
            contexts[old_arm] = source["initial_context"]
        plan = load(plans_root / f"{row['id']}.json")
        if plan["id"] != row["id"] or plan["question"] != row["question"] or not plan.get("decomposed_questions"):
            raise ValueError(f"Offline decomposition identity mismatch: {row['id']}")
        prepared[row["id"]] = {"question": row["question"], "contexts": contexts, "plan": plan["decomposed_questions"]}

    contract = {
        "experiment": "repaired-components-smoke100-v3-direct-first", "stage": "smoke-100", "dataset": "hotpotqa",
        "ordered_ids_sha256": digest([row["id"] for row in rows]), "arms": list(ARM_CONTEXTS),
        "context_sources": ARM_CONTEXTS, "dsrr_arms": sorted(DSRR_ARMS),
        "engine_sha256": hashlib.sha256((ROOT / "src/hipporag/qa_rescue.py").read_bytes()).hexdigest(),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "qa_model": model_cfg["chat_model"], "qa_endpoint": model_cfg["api_base"], "qa_body": body,
        "output_protocol": "lines_v1", "repair_mode": True, "direct_first": True,
        "retrieval": "DSRR only: sealed HotpotQA index, Native10 rescue; direct arms none",
        "decomposition": "existing offline decomposed_questions; no planner calls", "runtime_gold_access": "none_at_runtime",
    }
    fingerprint = digest(contract)
    if (OUT / "run-manifest.json").exists() and load(OUT / "run-manifest.json") != contract:
        raise ValueError("Existing output contract differs; choose a new output root")
    if not (OUT / "run-manifest.json").exists():
        atomic(OUT / "run-manifest.json", contract)

    with httpx.Client(timeout=30, follow_redirects=False) as client:
        listed = client.get(model_cfg["api_base"].rstrip("/") + "/models")
        listed.raise_for_status()
        if model_cfg["chat_model"] not in [m["id"] for m in listed.json()["data"]]:
            raise ValueError("Configured model is not served")
        tokenizer = client.post("http://127.0.0.1:12030/tokenize", json={
            "model": model_cfg["chat_model"], "messages": [{"role": "user", "content": "preflight"}],
            "add_generation_prompt": True, "chat_template_kwargs": body["chat_template_kwargs"],
        })
        tokenizer.raise_for_status()
        if not isinstance(tokenizer.json().get("count"), int):
            raise ValueError("Tokenizer did not return a count")
    atomic(OUT / "preflight.json", {"at": now(), "configured_workers": 5, "index_instances": 1,
                                     "model": model_cfg["chat_model"], "endpoint": model_cfg["api_base"],
                                     "contract_sha256": fingerprint, "runtime_gold_access": "none_at_runtime"})
    if args.preflight_only:
        print("PREFLIGHT PASS")
        return

    cfg = parse_sealed_index_config(paths, "hotpotqa", OUT / "recognition-cache")
    cfg.qa_tokenizer_url = "http://127.0.0.1:12030/tokenize"
    cfg.reranker_base_url = "http://127.0.0.1:12002/v1"
    cfg.reranker_model_name = "bge-reranker-v2-m3"
    cfg.llm_extra_body = body
    settings = RescueSettings(answer_tokens=int(model_cfg["max_tokens"]), seed_tokens=int(model_cfg["max_tokens"]))
    active = 0
    peak = 0
    activity_lock = threading.Lock()

    with HippoRAG(global_config=cfg) as rag:
        if not rag.ready_to_retrieve:
            rag.prepare_retrieval_objects()
        runtime = CacheOpenAI.from_experiment_config(BaseConfig(
            llm_name=model_cfg["chat_model"], llm_base_url=model_cfg["api_base"], temperature=0,
            max_new_tokens=int(model_cfg["max_tokens"]), max_retry_attempts=0,
            llm_extra_body=body, llm_cache_dir=str(OUT / "recognition-cache"),
        ))
        rag.qa_llm = runtime
        rag.extraction_llm = runtime
        if rag.rerank_filter is not None:
            rag.rerank_filter.llm_infer_fn = runtime.infer
        try:
            for arm, source_arm in ARM_CONTEXTS.items():
                def one(row):
                    nonlocal active, peak
                    qid = row["id"]
                    target = OUT / arm / "items" / f"{qid}.json"
                    if target.exists():
                        prior = load(target)
                        if prior.get("status") == "success" and prior.get("fingerprint") == fingerprint and prior.get("query_id") == qid:
                            return
                        raise ValueError(f"Invalid prior item: {target}")
                    with activity_lock:
                        active += 1
                        peak = max(peak, active)
                    adapter = HippoRescueAdapter(rag)
                    local = httpx.Client(timeout=240, follow_redirects=False)
                    calls, events = [], []
                    info = prepared[qid]
                    passages = [Passage(**passage) for passage in info["contexts"][source_arm]]
                    try:
                        def emit(event):
                            events.append(event)
                            atomic(OUT / arm / "traces" / f"{qid}.json", {"fingerprint": fingerprint, "events": events})

                        def count(messages):
                            response = local.post("http://127.0.0.1:12030/tokenize", json={
                                "model": model_cfg["chat_model"], "messages": messages, "add_generation_prompt": True,
                                "chat_template_kwargs": body["chat_template_kwargs"],
                            })
                            response.raise_for_status()
                            return response.json()["count"]

                        def llm(messages, schema, budget):
                            if schema is not None:
                                raise ValueError("lines_v1 must not send JSON schema")
                            token_count = count(messages)
                            if token_count > settings.input_tokens or token_count + budget > settings.context_window:
                                raise ValueError("Request exceeds registered context budget")
                            payload = {**body, "model": model_cfg["chat_model"], "messages": messages,
                                       "temperature": 0, "max_tokens": budget}
                            request_path = OUT / "requests" / f"{digest(payload)}.json"
                            if request_path.exists():
                                saved = load(request_path)
                                if saved.get("status") != "responded" or saved.get("payload") != payload:
                                    raise ValueError("Uncertain or mismatched cached local request")
                            else:
                                atomic(request_path, {"status": "started", "payload": payload, "at": now()})
                                started = time.monotonic()
                                response = local.post(model_cfg["api_base"].rstrip("/") + "/chat/completions", json=payload)
                                saved = {"status": "responded", "payload": payload, "http_status": response.status_code,
                                         "response": response.json(), "seconds": time.monotonic() - started, "at": now()}
                                atomic(request_path, saved)
                            if saved["http_status"] != 200:
                                raise ValueError(f"QA request failed: {saved['http_status']}")
                            choice = saved["response"]["choices"][0]
                            if choice["finish_reason"] != "stop" or not isinstance(choice["message"].get("content"), str):
                                raise ValueError("QA request did not finish with final content")
                            meta = {**saved["response"]["usage"], "finish_reason": choice["finish_reason"],
                                    "effective_thinking": False, "request": str(request_path)}
                            calls.append(meta)
                            return choice["message"]["content"], meta

                        if arm in DSRR_ARMS:
                            def retrieve(seed, round_number):
                                path = OUT / arm / "retrieval" / qid / f"{digest({'seed': seed, 'round': round_number})}.json"
                                if path.exists():
                                    return [Passage(**value) for value in load(path)["passages"]]
                                native, dense = adapter.branches(seed, 10, 0, round_number)
                                extra = merge_passages(native, dense)
                                atomic(path, {"seed": seed, "round": round_number, "passages": [vars(value) for value in extra]})
                                return extra
                            result = SequentialRescue(llm, retrieve, count, settings, emit,
                                                      output_protocol="lines_v1", repair_mode=True,
                                                      direct_first=True).run(
                                info["question"], passages, decomposed_questions=info["plan"])
                            answer = result["answer"]
                            final_context = result["context"]
                        else:
                            data = {"original_question": info["question"], "current_question": info["question"],
                                    "completed_qa": [], "context_all": [{"passage_id": p.id, "text": p.text} for p in passages]}
                            raw, _ = llm([{"role": "system", "content": "Answer the question using supplied context. " + ANSWER_INSTRUCTION},
                                          {"role": "user", "content": json.dumps(data, ensure_ascii=False)}], None, settings.answer_tokens)
                            parsed = parse_answer(raw)
                            if not set(parsed["evidence_ids"]) <= {p.id for p in passages}:
                                raise ValueError("Direct answer cited a passage outside its actual context")
                            answer = parsed["answer"] if parsed["answerable"] else "Unknown"
                            result = {"answer": answer, "context": passages, "history": [], "events": [], "calls": calls,
                                      "rescue_rounds": 0, "fallback": False, "completed_sequential": False}
                            final_context = passages
                        atomic(target, {"status": "success", "fingerprint": fingerprint, "query_id": qid,
                                        "question": info["question"], "arm": arm, "context_source_arm": source_arm,
                                        "answer": answer, "context_ids": [p.id for p in final_context],
                                        "initial_context_ids": [p.id for p in passages], "calls": calls, "events": events,
                                        "result": {**result, "context": [vars(p) for p in final_context]},
                                        "runtime_gold_access": "none_at_runtime"})
                    finally:
                        local.close()
                        adapter.close()
                        with activity_lock:
                            active -= 1

                with ThreadPoolExecutor(max_workers=5) as executor:
                    list(executor.map(one, rows))
        finally:
            runtime.close()

    # Offline evaluation starts only after all arms completed.
    answers = {row["id"]: row["answers"] for row in map(json.loads, (ROOT / "experiment/shared/00_1000_query/hotpotqa.jsonl").read_text(encoding="utf8").splitlines())}
    evidence = gold_evidence()
    summary = {"experiment": contract["experiment"], "stage": "smoke-100", "dataset": "hotpotqa", "requested": 100,
               "configured_workers": 5, "peak_active_items": peak, "contract_sha256": fingerprint,
               "runtime_gold_access": "none_at_runtime", "arms": {}}
    for arm in ARM_CONTEXTS:
        items = [load(OUT / arm / "items" / f"{row['id']}.json") for row in rows]
        predictions = [item["answer"] for item in items]
        refs = [answers[row["id"]] for row in rows]
        em = QAExactMatch().calculate_metric_scores(refs, predictions)[0]
        f1 = QAF1Score().calculate_metric_scores(refs, predictions)[0]
        metrics = {"completed": len(items), "failed": 0, "duplicates": 0, **em, **f1,
                   "calls": sum(len(item["calls"]) for item in items),
                   "rescue_rounds": sum(item["result"].get("rescue_rounds", 0) for item in items),
                   "fallback": sum(bool(item["result"].get("fallback")) for item in items),
                   "runtime_gold_access": "none_at_runtime"}
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            metrics[key] = sum(call.get(key, 0) for item in items for call in item["calls"])
        for k in (1, 2, 5):
            metrics[f"recall_at_{k}"] = sum(
                len(set(item["context_ids"][:k]) & evidence[item["query_id"]]) / len(evidence[item["query_id"]]) for item in items
            ) / len(items)
        metrics["coverage_at_5"] = metrics["recall_at_5"]
        metrics["full_support_at_5"] = sum(evidence[item["query_id"]] <= set(item["context_ids"][:5]) for item in items) / len(items)
        metrics["fcr"] = sum(evidence[item["query_id"]] <= set(item["context_ids"]) for item in items) / len(items)
        metrics["avg_context_characters"] = sum(
            sum(len(p["text"]) for p in prepared[item["query_id"]]["contexts"][item["context_source_arm"]]) for item in items
        ) / len(items)
        summary["arms"][arm] = metrics
    atomic(OUT / "summary-100.json", summary)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
