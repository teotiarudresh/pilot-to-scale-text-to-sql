"""Validate/import external, independently evaluated trajectory records."""
import hashlib
from collections import defaultdict
from .selection import Observation

POLICIES = ('p0', 'p1', 'p2', 'p3')
WORKFLOWS = ('support', 'engineering', 'analytics')


def partition(group, seed=20261011):
    bucket = int(hashlib.sha256(f'{seed}:{group}'.encode()).hexdigest()[:8], 16) % 100
    return 'development' if bucket < 20 else ('pilot' if bucket < 60 else 'heldout')


def load_clusters(rows, workflow, split='pilot', repeats=4, evidence='benchmark'):
    if workflow not in WORKFLOWS or split not in {'pilot', 'development', 'heldout'}:
        raise ValueError('Unknown workflow or split')
    groups, keys, splits = defaultdict(list), set(), {}
    for row in rows:
        key = (row['workflow'], row['task_id'], row['policy'], row['repeat'])
        if key in keys:
            raise ValueError('Duplicate trajectory')
        keys.add(key)
        group_key = (row['workflow'], row['group_id'])
        if group_key in splits and splits[group_key] != row['split']:
            raise ValueError('Group leakage across partitions')
        splits[group_key] = row['split']
        if row['workflow'] != workflow or row['split'] != split:
            continue
        if row['policy'] not in POLICIES or row['evidence'] != evidence:
            raise ValueError('Policy/evidence mismatch')
        if not isinstance(row['correct'], bool) or not isinstance(row['accepted'], bool):
            raise ValueError('Outcomes must be booleans')
        groups[(row['task_id'], row['policy'])].append(row)
    streams = {p: [] for p in POLICIES}
    task_sets = {p: {t for t, pol in groups if pol == p} for p in POLICIES}
    if not task_sets['p0'] or any(task_sets[p] != task_sets['p0'] for p in POLICIES):
        raise ValueError('Complete balanced task-policy coverage required')
    for task in sorted(task_sets['p0']):
        for policy in POLICIES:
            block = groups[(task, policy)]
            if len(block) != repeats or {r['repeat'] for r in block} != set(range(repeats)):
                raise ValueError('Incomplete repeated task cluster')
            streams[policy].append(Observation(
                sum(r['correct'] and r['accepted'] for r in block)/repeats,
                sum(not r['correct'] and r['accepted'] for r in block)/repeats,
                sum(r['operating_cost'] for r in block)/repeats,
                sum(r['evaluation_cost'] for r in block)))
    return streams
