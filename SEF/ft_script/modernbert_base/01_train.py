#!/usr/bin/env python3
"""ModernBERT SEF training adapted from the preserved BERT trainer.

Uses shared YAML settings and model/data-specific overrides. Long-input data
are length-audited with no silent truncation. Resume is optimizer-step exact.
Training is the only direct model-weight loader here; inference uses services.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
import torch
import yaml
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, roc_auc_score
from torch.nn.utils import clip_grad_norm_
from torch.utils.data import DataLoader, Dataset
from transformers import AutoConfig, AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup
from sef_train_config import load_training_config

EXPECTED_FORMAT = "<question>{question}</question><context>{context}</context>"
STATE_FILE = "trainer_state.pt"
RUN_MANIFEST = "run_manifest.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path(__file__).with_name("modernbert_dense_weight1.yaml"))
    parser.add_argument("--run-name", default=None, help="Required only for a new run.")
    parser.add_argument("--resume-from", type=Path, default=None,
                        help="checkpoint-step-N directory containing trainer_state.pt.")
    parser.add_argument("--epochs", type=int, default=None,
                        help="Total planned epochs of this continuous run; must equal saved value on resume.")
    parser.add_argument("--dry-run", action="store_true", help="Run one micro-step without artifacts.")
    parser.add_argument("--validate-only", action="store_true", help="Validate config/data/tokenizer without loading weights or CUDA.")
    return parser.parse_args()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def atomic_torch_save(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    torch.save(payload, temporary)
    os.replace(temporary, path)


def load_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for line_number, line in enumerate(f, 1):
            row = json.loads(line)
            required = {"pair_id", "dataset", "question_id", "query", "context", "input_text", "label"}
            if not required <= row.keys(): raise ValueError(f"{path}:{line_number} missing fields")
            expected = f"<question>{row['query']}</question><context>{row['context']}</context>"
            if row["input_text"] != expected: raise ValueError(f"{path}:{line_number} violates XML protocol")
            if row["label"] not in (0, 1): raise ValueError(f"{path}:{line_number} invalid label")
            rows.append(row)
    return rows


class PairDataset(Dataset):
    def __init__(self, rows: list[dict[str, Any]]): self.rows = rows
    def __len__(self) -> int: return len(self.rows)
    def __getitem__(self, index: int) -> dict[str, Any]: return self.rows[index]


def make_collator(tokenizer, max_length: int):
    def collate(rows: list[dict[str, Any]]) -> dict[str, torch.Tensor]:
        # Dataset preparation must enforce the token budget; never silently
        # truncate support evidence or XML closing tags during training.
        encoded = tokenizer([row["input_text"] for row in rows], padding=True, truncation=False,
                            return_tensors="pt")
        if encoded['input_ids'].shape[1] > max_length:
            raise ValueError(f'Dataset contains input longer than {max_length} tokens; rebuild instead of truncating')
        encoded["labels"] = torch.tensor([row["label"] for row in rows], dtype=torch.long)
        return encoded
    return collate


def make_epoch_loader(dataset: Dataset, *, epoch: int, seed: int, batch_size: int, num_workers: int, collate_fn) -> DataLoader:
    """Deterministic epoch-specific permutation; rebuilding it permits exact cursor recovery."""
    generator = torch.Generator(); generator.manual_seed(seed + epoch)
    return DataLoader(dataset, batch_size=batch_size, shuffle=True, generator=generator, num_workers=num_workers,
                      pin_memory=True, collate_fn=collate_fn)


def evaluate(model, loader, device: torch.device) -> dict[str, float]:
    model.eval(); losses=[]; labels=[]; probabilities=[]
    with torch.no_grad():
        for batch in loader:
            batch = {key: value.to(device, non_blocking=True) for key, value in batch.items()}
            result = model(**batch)
            losses.append(float(result.loss.detach().cpu()))
            labels.extend(batch["labels"].detach().cpu().tolist())
            probabilities.extend(torch.softmax(result.logits, dim=-1)[:, 1].detach().cpu().tolist())
    predictions = [int(value >= 0.5) for value in probabilities]
    precision, recall, f1, _ = precision_recall_fscore_support(labels, predictions, average="binary", zero_division=0)
    return {"loss": float(np.mean(losses)), "accuracy": float(accuracy_score(labels, predictions)),
            "precision": float(precision), "recall": float(recall), "f1": float(f1),
            "auroc": float(roc_auc_score(labels, probabilities)), "n": float(len(labels))}


def capture_rng() -> dict[str, Any]:
    return {"python": random.getstate(), "numpy": np.random.get_state(), "torch_cpu": torch.get_rng_state(),
            "torch_cuda": torch.cuda.get_rng_state_all()}


def restore_rng(state: dict[str, Any]) -> None:
    random.setstate(state["python"]); np.random.set_state(state["numpy"]); torch.set_rng_state(state["torch_cpu"])
    torch.cuda.set_rng_state_all(state["torch_cuda"])


def make_state(*, completed_epoch: int, resume_epoch: int, next_micro_step: int, global_update_step: int,
               total_epochs: int, best_f1: float, metrics: list[dict], model, optimizer, scheduler, scaler,
               immutable: dict) -> dict[str, Any]:
    return {"format_version": 3, "completed_epoch": completed_epoch, "resume_epoch": resume_epoch,
            "next_micro_step": next_micro_step, "global_update_step": global_update_step,
            "total_epochs": total_epochs, "best_validation_f1": best_f1, "metrics": metrics,
            "model_state_dict": model.state_dict(), "optimizer_state_dict": optimizer.state_dict(),
            "scheduler_state_dict": scheduler.state_dict(), "scaler_state_dict": scaler.state_dict(),
            "rng_state": capture_rng(), "immutable": immutable}


def save_checkpoint(*, checkpoint_dir: Path, tokenizer, model, state: dict[str, Any]) -> None:
    if checkpoint_dir.exists(): raise FileExistsError(f"Refusing to overwrite checkpoint: {checkpoint_dir}")
    checkpoint_dir.mkdir(parents=True)
    model.save_pretrained(checkpoint_dir); tokenizer.save_pretrained(checkpoint_dir)
    atomic_torch_save(checkpoint_dir / STATE_FILE, state)


def prune_step_checkpoints(output_root: Path, keep: int) -> None:
    checkpoints = sorted(output_root.glob("checkpoint-step-*"), key=lambda p: int(p.name.rsplit("-", 1)[1]))
    for path in checkpoints[:-keep]: shutil.rmtree(path)


def main() -> None:
    args = parse_args(); cfg=load_training_config(args.config); spec=dict(cfg["training"])
    if spec.get('expected_model_type') != 'modernbert' or float(spec.get('positive_class_weight', 0)) != 1.0:
        raise ValueError('Current paper permits ModernBERT with equal 1:1 class weights only')
    if cfg["input_protocol"]["format"] != EXPECTED_FORMAT or cfg["input_protocol"]["field"] != "input_text":
        raise ValueError("Training input protocol mismatch")
    total_epochs=int(args.epochs if args.epochs is not None else spec["epochs"])
    if total_epochs <= 0: raise ValueError("--epochs must be positive")
    os.environ["CUDA_VISIBLE_DEVICES"] = str(spec["cuda_visible_devices"])
    device=torch.device("cuda:0")

    data_root=Path(spec["dataset_root"]); train_path=data_root/"train.jsonl"; valid_path=data_root/"validation.jsonl"; pair_manifest=data_root/"manifest.json"
    dataset_manifest=json.loads(pair_manifest.read_text(encoding="utf-8"))
    if dataset_manifest['status']!='complete' or dataset_manifest["model_input_protocol"]["format"] != EXPECTED_FORMAT: raise ValueError("pair manifest protocol mismatch")
    train_rows, valid_rows=load_rows(train_path), load_rows(valid_path)
    if len(train_rows)!=54000 or len(valid_rows)!=6000: raise ValueError("Expected audited 54k/6k pairs")
    for split_name, rows, expected in (("train",train_rows,54000),("validation",valid_rows,6000)):
        counts=Counter((row["dataset"],row["label"]) for row in rows)
        if any(counts[(dataset,label)]!=expected//6 for dataset in ("hotpotqa","two_wiki","musique") for label in (0,1)):
            raise ValueError(f"{split_name} balance invalid: {counts}")

    base_model=Path(spec["base_model_path"]); batch_size=int(spec["train_batch_size"]); accumulation=int(spec["gradient_accumulation_steps"])
    model_config=AutoConfig.from_pretrained(base_model,local_files_only=True)
    if model_config.model_type!=spec['expected_model_type']:raise ValueError('Unexpected model architecture')
    if int(spec['max_length'])>model_config.max_position_embeddings:raise ValueError('Input length exceeds native model support')
    tokenizer=AutoTokenizer.from_pretrained(base_model,local_files_only=True)
    if spec['expected_model_type']=='modernbert':
        policy=dataset_manifest['configuration']['input_length_policy']
        if policy['max_tokens']!=int(spec['max_length']) or policy['tokenizer_sha256']!=file_sha256(base_model/'tokenizer.json'):raise ValueError('Dataset/model tokenizer or length mismatch')
        ready=json.loads((data_root.parent/'READY.json').read_text())
        if ready['status']!='audited_ready_for_training':raise ValueError('Dataset has not passed audit')
    train_hashes={row['question_hash'] for row in train_rows};dev_hashes={row['question_hash'] for row in valid_rows}
    if train_hashes&dev_hashes:raise ValueError('Train/dev question overlap')
    if any(int(r['input_tokens'])>int(spec['max_length']) for r in train_rows+valid_rows):raise ValueError('Overlength dataset input')
    if batch_size<1 or accumulation<1:raise ValueError('Batch sizes must be positive')
    if int(spec["num_workers"]) != 0: raise ValueError("Exact step resume requires num_workers=0")
    raw_micro_steps=(len(train_rows)+batch_size-1)//batch_size
    updates_per_epoch=(raw_micro_steps+accumulation-1)//accumulation
    total_updates=updates_per_epoch*total_epochs
    save_steps=int(spec["save_steps"]); keep_steps=int(spec["keep_last_step_checkpoints"]); max_checkpoint_dirs=int(spec["max_checkpoint_dirs"])
    if bool(spec.get("save_every_epoch", False)):
        raise ValueError("This trainer uses step-only checkpoints; set save_every_epoch: false")
    if save_steps <= 0 or keep_steps <= 0 or max_checkpoint_dirs <= 0:
        raise ValueError("save_steps, keep_last_step_checkpoints, and max_checkpoint_dirs must be positive")
    # Checkpoints are step-only. The final update is always persisted even if it
    # is not a multiple of save_steps, so a completed run has a resumable terminal state.
    planned_regular_step_checkpoints = total_epochs * updates_per_epoch // save_steps
    planned_step_checkpoints = planned_regular_step_checkpoints + int(total_updates % save_steps != 0)
    planned_checkpoint_dirs = planned_step_checkpoints + 1  # step checkpoints + best
    if keep_steps < planned_step_checkpoints:
        raise ValueError(f"keep_last_step_checkpoints={keep_steps} would delete planned checkpoint candidates; need >= {planned_step_checkpoints}")
    if planned_checkpoint_dirs > max_checkpoint_dirs:
        raise ValueError(f"Configured run would retain {planned_checkpoint_dirs} checkpoint directories, above max_checkpoint_dirs={max_checkpoint_dirs}")
    if args.validate_only:
        print(json.dumps({'status':'validated_without_model_loading','model_type':model_config.model_type,
              'train_pairs':len(train_rows),'validation_pairs':len(valid_rows),'max_length':int(spec['max_length']),
              'effective_batch_size':batch_size*accumulation,'updates_per_epoch':updates_per_epoch,
              'total_updates':total_updates,'planned_step_checkpoints':planned_step_checkpoints,
              'checkpoint_directory_limit':max_checkpoint_dirs,'attention_implementation':spec['attention_implementation']}))
        return
    if not torch.cuda.is_available():raise RuntimeError('CUDA requested but unavailable')
    immutable={"base_model":str(base_model),"base_model_sha256":file_sha256(base_model/"model.safetensors"),
               "dataset_manifest_sha256":file_sha256(pair_manifest),"train_jsonl_sha256":file_sha256(train_path),
               "validation_jsonl_sha256":file_sha256(valid_path),"input_protocol":EXPECTED_FORMAT,
               "train_batch_size":batch_size,"gradient_accumulation_steps":accumulation,
               "learning_rate":float(spec["learning_rate"]),"weight_decay":float(spec["weight_decay"]),
               "warmup_ratio":float(spec["warmup_ratio"]),"max_length":int(spec["max_length"]),
               "save_steps":save_steps,"num_workers":0,
               "positive_class_weight":float(spec.get('positive_class_weight',1.0)),"selection_policy":cfg.get('selection'),
               'seed':int(spec['seed']),'model_type':model_config.model_type,
               'model_config_sha256':file_sha256(base_model/'config.json'),'tokenizer_sha256':file_sha256(base_model/'tokenizer.json'),
               'attention_implementation':spec['attention_implementation'],'mixed_precision':spec['mixed_precision'],
               'gradient_checkpointing':bool(spec['gradient_checkpointing']),'trainer_sha256':file_sha256(Path(__file__))}

    resume_state=None
    if args.resume_from:
        checkpoint=args.resume_from.resolve()
        if not checkpoint.name.startswith("checkpoint-step-"):
            raise ValueError("--resume-from must name checkpoint-step-N; `best/` is inference-only")
        state_path=checkpoint/STATE_FILE
        if not state_path.exists(): raise FileNotFoundError(f"Missing exact-resume state: {state_path}")
        resume_state=torch.load(state_path,map_location="cpu",weights_only=False)
        if resume_state.get("format_version") != 3: raise ValueError("Checkpoint predates step-resume format v3; begin a new run")
        if resume_state["total_epochs"] != total_epochs: raise ValueError("Total epochs differ from checkpoint; do not reset scheduler")
        if resume_state["immutable"] != immutable: raise ValueError("Checkpoint/data/config fingerprint mismatch")
        output_root=checkpoint.parent; run_name=output_root.name
        if args.run_name and args.run_name != run_name: raise ValueError("--run-name conflicts with checkpoint parent")
    else:
        run_name=args.run_name or str(spec["run_name"]); output_root=Path(spec["output_root"])/run_name
        if output_root.exists() and not args.dry_run: raise FileExistsError(f"Refusing to overwrite run: {output_root}")

    seed=int(spec["seed"]); random.seed(seed); np.random.seed(seed); torch.manual_seed(seed); torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic=True; torch.backends.cudnn.benchmark=False
    model_source=args.resume_from if args.resume_from else base_model
    tokenizer=AutoTokenizer.from_pretrained(model_source,local_files_only=True)
    model=AutoModelForSequenceClassification.from_pretrained(model_source,num_labels=2,local_files_only=True,
          attn_implementation=spec['attention_implementation'],ignore_mismatched_sizes=not bool(args.resume_from),
          id2label={0:'delete',1:'keep'},label2id={'delete':0,'keep':1}).to(device)
    if spec['gradient_checkpointing']:model.gradient_checkpointing_enable()
    train_dataset=PairDataset(train_rows); validation_loader=DataLoader(PairDataset(valid_rows),batch_size=int(spec["eval_batch_size"]),
        shuffle=False,num_workers=0,pin_memory=True,collate_fn=make_collator(tokenizer,int(spec["max_length"])))
    optimizer=torch.optim.AdamW(model.parameters(),lr=float(spec["learning_rate"]),weight_decay=float(spec["weight_decay"]))
    warmup_updates=int(total_updates*float(spec["warmup_ratio"]))
    scheduler=get_linear_schedule_with_warmup(optimizer,num_warmup_steps=warmup_updates,num_training_steps=total_updates)
    scaler=torch.amp.GradScaler("cuda",enabled=spec["mixed_precision"]=="fp16")

    if resume_state:
        model.load_state_dict(resume_state["model_state_dict"]); optimizer.load_state_dict(resume_state["optimizer_state_dict"])
        scheduler.load_state_dict(resume_state["scheduler_state_dict"]); scaler.load_state_dict(resume_state["scaler_state_dict"])
        restore_rng(resume_state["rng_state"]); epoch=int(resume_state["resume_epoch"]); start_micro=int(resume_state["next_micro_step"])
        global_update=int(resume_state["global_update_step"]); best_f1=float(resume_state["best_validation_f1"]); metrics=list(resume_state["metrics"])
    else:
        epoch=1; start_micro=0; global_update=0; best_f1=-1.0; metrics=[]
        if not args.dry_run:
            output_root.mkdir(parents=True)
            atomic_json(output_root/RUN_MANIFEST,{"format_version":3,"created_unix":time.time(),"run_name":run_name,
                "device":torch.cuda.get_device_name(0),"cuda_visible_devices":os.environ["CUDA_VISIBLE_DEVICES"],
                "total_epochs":total_epochs,"micro_steps_per_epoch":raw_micro_steps,"optimizer_updates_per_epoch":updates_per_epoch,
                "total_updates":total_updates,"warmup_updates":warmup_updates,"planned_step_checkpoints":planned_step_checkpoints,
                "checkpoint_policy":"step-only; final update always checkpointed; no epoch checkpoint", "immutable":immutable,"config":cfg})

    while epoch <= total_epochs:
        loader=make_epoch_loader(train_dataset,epoch=epoch,seed=seed,batch_size=batch_size,num_workers=0,collate_fn=make_collator(tokenizer,int(spec["max_length"])))
        if start_micro >= len(loader): raise ValueError("Checkpoint micro-step cursor is outside this epoch")
        model.train(); optimizer.zero_grad(set_to_none=True); losses=[]
        for micro_index,batch in enumerate(loader):
            if micro_index < start_micro: continue
            batch={key:value.to(device,non_blocking=True) for key,value in batch.items()}
            with torch.autocast(device_type="cuda",dtype=torch.float16,enabled=spec["mixed_precision"]=="fp16"):
                result=model(**batch)
                if float(spec.get('positive_class_weight',1.0))!=1.0:
                    weights=torch.tensor([1.0,float(spec['positive_class_weight'])],device=device)
                    raw_loss=torch.nn.functional.cross_entropy(result.logits,batch['labels'],weight=weights)
                else:raw_loss=result.loss
                loss=raw_loss/accumulation
            scaler.scale(loss).backward(); losses.append(float(loss.detach().cpu())*accumulation)
            micro_done=micro_index+1; update_boundary=(micro_done%accumulation==0 or micro_done==len(loader))
            if update_boundary:
                scaler.unscale_(optimizer); clip_grad_norm_(model.parameters(),1.0); scaler.step(optimizer); scaler.update(); scheduler.step(); optimizer.zero_grad(set_to_none=True)
                global_update += 1
                if not args.dry_run and global_update % save_steps == 0 and micro_done < len(loader):
                    state=make_state(completed_epoch=epoch-1,resume_epoch=epoch,next_micro_step=micro_done,global_update_step=global_update,
                        total_epochs=total_epochs,best_f1=best_f1,metrics=metrics,model=model,optimizer=optimizer,scheduler=scheduler,scaler=scaler,immutable=immutable)
                    save_checkpoint(checkpoint_dir=output_root/f"checkpoint-step-{global_update:08d}",tokenizer=tokenizer,model=model,state=state)
                    prune_step_checkpoints(output_root,keep_steps)
            if args.dry_run: break
        if args.dry_run: break
        validation=evaluate(model,validation_loader,device)
        record={"epoch":epoch,"global_update_step":global_update,"train_loss":float(np.mean(losses)),"validation":validation,"lr":scheduler.get_last_lr()[0]}
        metrics.append(record); print(json.dumps(record),flush=True)
        new_best=validation["f1"]>best_f1
        if new_best: best_f1=validation["f1"]
        epoch_state=make_state(completed_epoch=epoch,resume_epoch=epoch+1,next_micro_step=0,global_update_step=global_update,total_epochs=total_epochs,
            best_f1=best_f1,metrics=metrics,model=model,optimizer=optimizer,scheduler=scheduler,scaler=scaler,immutable=immutable)
        # Persist the terminal update even when it is not aligned to save_steps.
        if global_update == total_updates and global_update % save_steps != 0:
            save_checkpoint(checkpoint_dir=output_root/f"checkpoint-step-{global_update:08d}",tokenizer=tokenizer,model=model,state=epoch_state)
        if new_best:
            best_dir=output_root/"best"; best_dir.mkdir(exist_ok=True); model.save_pretrained(best_dir); tokenizer.save_pretrained(best_dir)
            atomic_torch_save(best_dir/STATE_FILE,epoch_state)
        atomic_json(output_root/"metrics.json",{"epochs":metrics,"best_f1":best_f1,"latest_epoch":epoch,"global_update_step":global_update})
        epoch += 1; start_micro = 0
    if not args.dry_run and 'selection' in cfg:
        from sef_modernbert_selection import select_all
        select_all(model,tokenizer,valid_rows,validation_loader,output_root,device,cfg['selection'])
    if not args.dry_run:
        atomic_json(output_root/"completed.json",{"status":"complete","total_epochs":total_epochs,"best_validation_f1":best_f1,
                    "global_update_step":global_update,"epochs":metrics})

if __name__ == "__main__": main()
