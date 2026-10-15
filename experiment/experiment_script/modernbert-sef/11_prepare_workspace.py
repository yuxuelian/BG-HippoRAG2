#!/usr/bin/env python3
"""Copy the current numbered source/config to a NEW owned result workspace."""
import argparse, json, shutil, hashlib
from pathlib import Path
ROOT=next(p for p in Path(__file__).resolve().parents if (p/'SEF').is_dir() and (p/'experiment').is_dir())
def main():
    p=argparse.ArgumentParser();p.add_argument('--run-id',required=True);a=p.parse_args()
    if not a.run_id or not all(c.isalnum() or c in '-_' for c in a.run_id):raise ValueError('Unsafe run ID')
    src=Path(__file__).resolve().parent;owner=ROOT/'experiment/experiment_results'/a.run_id
    if owner.exists():raise FileExistsError('Never overwrite existing frozen run scripts; resume original copy instead')
    (owner/'scripts').mkdir(parents=True);(owner/'logs').mkdir()
    manifest={}
    for f in src.glob('*.py'):
        shutil.copy2(f,owner/'scripts'/f.name);manifest[f.name]=hashlib.sha256(f.read_bytes()).hexdigest()
    shutil.copytree(src/'configs',owner/'configs')
    (owner/'source-snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n');print(owner)
if __name__=='__main__':main()
