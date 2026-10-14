"""Shared YAML inheritance for SEF trainers; no models or device initialization."""
from copy import deepcopy
from pathlib import Path
import yaml

PATH_FIELDS = ('base_model_path', 'dataset_root', 'output_root')


def merge(base, override):
    result = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = merge(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def load_training_config(path, visited=None):
    path = Path(path).resolve()
    visited = set() if visited is None else set(visited)
    if path in visited:
        raise ValueError('Circular config inheritance')
    visited.add(path)
    cfg = yaml.safe_load(path.read_text(encoding='utf8'))
    if not isinstance(cfg, dict):
        raise ValueError('Configuration must be a mapping')
    parent = cfg.pop('extends', None)
    cfg = merge(load_training_config(path.parent / parent, visited), cfg) if parent else cfg
    # Relative model/data/output paths refer to the project root, not shell cwd.
    root = Path(__file__).resolve().parents[2]
    for key in PATH_FIELDS:
        if key in cfg.get('training', {}):
            p = Path(cfg['training'][key])
            cfg['training'][key] = str(p if p.is_absolute() else root / p)
    return cfg
