"""Gold-blind SEF selection with independent branch-prefix protection."""
import math

DEFAULT_POLICY = {'native_keep_top_k': 5, 'dense_keep_top_k': 5}


def policy_from_config(config):
    raw = config.get('sef_selection', {})
    policy = {**DEFAULT_POLICY, **raw}
    if set(policy) != set(DEFAULT_POLICY):
        raise ValueError('Unknown SEF selection policy field')
    for name, value in policy.items():
        if type(value) is not int or value < 0:
            raise ValueError(f'{name} must be a nonnegative integer')
    return policy


def protected_keys(pool, native_ranked, dense_ranked, policy):
    """Protect branch-local prefixes, not the first N entries of merged Dense tail."""
    if not pool or len(set(pool)) != len(pool):
        raise ValueError('Pool must be nonempty and unique')
    for branch in (native_ranked, dense_ranked):
        if len(branch) != len(set(branch)) or not set(branch) <= set(pool):
            raise ValueError('Branch IDs must be unique members of the frozen pool')
    protected = set(native_ranked[:policy['native_keep_top_k']])
    protected.update(dense_ranked[:policy['dense_keep_top_k']])
    return [key for key in pool if key in protected]


def select_with_protection(pool, protected, scores, threshold):
    """Only unprotected candidates require scores; protected inputs bypass SEF."""
    if not math.isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError('Threshold outside [0, 1]')
    pset = set(protected)
    if not pset <= set(pool) or len(pset) != len(protected):
        raise ValueError('Invalid protected IDs')
    pending = [key for key in pool if key not in pset]
    if [s['key'] for s in scores] != pending:
        raise ValueError('Scores must exactly match unprotected pool order')
    for s in scores:
        if not math.isfinite(s['probability']) or not 0 <= s['probability'] <= 1:
            raise ValueError('Invalid probability')
    accepted = pset | {s['key'] for s in scores if s['probability'] >= threshold}
    fallback = not accepted
    if fallback:
        accepted = {max(scores, key=lambda s: s['probability'])['key']}
    return [k for k in pool if k in accepted], fallback
