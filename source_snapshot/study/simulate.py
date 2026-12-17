"""Synthetic stress validation only; numbers are NOT LLM benchmark findings."""
import argparse
import csv
import json
import random
from pathlib import Path
from .selection import Config, Observation, select

SCENARIOS = {
    'one_eligible': [(0.65, .18, .18), (.97, .01, .30), (.75, .12, .38), (.90, .04, .80)],
    'none_eligible': [(.65, .18, .18), (.70, .15, .30), (.75, .12, .38), (.90, .04, .80)],
    'near_ties': [(.93, .02, .30), (.94, .02, .31), (.94, .02, .32), (.95, .02, .33)],
    'boundary': [(.79, .09, .30), (.81, .09, .31), (.83, .11, .32), (.90, .05, .61)],
    'zero_success': [(0., .40, .18), (0., .20, .30), (0., .10, .38), (0., 0., .40)],
}


def make_streams(parameters, n, seed, repeats=4):
    rng = random.Random(seed)
    streams = {f'p{i}': [] for i in range(len(parameters))}
    for _ in range(n):
        # Shared task difficulty creates dependence across policies and repeats,
        # while distinct task clusters remain independent.
        difficulty = rng.random()
        for i, (success, error, cost) in enumerate(parameters):
            outcomes = []
            for _ in range(repeats):
                draw = difficulty if rng.random() < .6 else rng.random()
                outcomes.append((draw < success, success <= draw < success+error))
            streams[f'p{i}'].append(Observation(
                sum(s for s, _ in outcomes)/repeats,
                sum(e for _, e in outcomes)/repeats,
                cost, .25))
    return streams


def run(out, seeds=30, n=1000):
    out.mkdir(parents=True, exist_ok=True)
    cfg = Config(evaluation_cap=.25)
    rows = []
    for scenario, parameters in SCENARIOS.items():
        eligible = [i for i, (s, e, c) in enumerate(parameters)
                    if s >= cfg.min_success and e <= cfg.max_incorrect_accept and c <= cfg.max_operating_cost]
        for seed in range(seeds):
            streams = make_streams(parameters, n, seed)
            for strategy in ('point', 'uniform', 'adaptive', 'ltt'):
                result = select(streams, cfg, budget=n*.25*4, strategy=strategy)
                chosen = int(result['selected'][1:]) if result['selected'] else None
                wrong = chosen is not None and chosen not in eligible
                regret = (parameters[chosen][2] - min(parameters[i][2] for i in eligible)
                          if chosen in eligible else None)
                rows.append(dict(evidence='synthetic', scenario=scenario, seed=seed,
                                 selector=strategy, decision=result['decision'],
                                 selected=result['selected'], spent=result['spent'],
                                 incorrect_recommendation=int(wrong),
                                 missed_eligible=int(bool(eligible) and chosen not in eligible),
                                 excess_cost=regret))
    with (out/'synthetic_trials.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader(); writer.writerows(rows)
    summary = []
    for scenario in SCENARIOS:
        for strategy in ('point', 'uniform', 'adaptive', 'ltt'):
            block = [r for r in rows if r['scenario'] == scenario and r['selector'] == strategy]
            summary.append(dict(scenario=scenario, selector=strategy, trials=len(block),
                                wrong=sum(r['incorrect_recommendation'] for r in block),
                                recommended=sum(r['decision']=='recommend' for r in block),
                                inconclusive=sum(r['decision']=='insufficient_evidence' for r in block),
                                mean_evaluation_cost=sum(r['spent'] for r in block)/len(block)))
    report = {'evidence':'SYNTHETIC ONLY; no provider calls', 'seeds':seeds,
              'task_clusters_per_policy':n, 'repeats_per_cluster':4,
              'currency':'arbitrary simulation cost units, not USD', 'results':summary}
    (out/'synthetic_summary.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=Path('results'))
    parser.add_argument('--seeds', type=int, default=30)
    parser.add_argument('--tasks', type=int, default=1000)
    args = parser.parse_args()
    if args.seeds < 1 or args.tasks < 1:
        parser.error('seeds and tasks must be positive')
    run(args.out, args.seeds, args.tasks)
