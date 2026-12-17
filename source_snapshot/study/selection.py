"""Bounded task-cluster selection using established concentration inequalities.

The adaptive priority is a research heuristic, not a new statistical guarantee.
Each observation is a NEW task cluster, with all its repetitions averaged.
Policy sampling may depend on prior observations, never on the next task's label.
"""
from dataclasses import dataclass, asdict
from math import exp, isfinite, log, sqrt


@dataclass(frozen=True)
class Observation:
    success: float
    incorrect_accept: float
    operating_cost: float
    evaluation_cost: float

    def validate(self, cost_cap):
        values = asdict(self)
        if not all(isfinite(v) for v in values.values()):
            raise ValueError("Non-finite observation")
        if not 0 <= self.success <= 1 or not 0 <= self.incorrect_accept <= 1:
            raise ValueError("Rates must be bounded")
        if self.success + self.incorrect_accept > 1 + 1e-12:
            raise ValueError("Correct acceptance and incorrect acceptance are disjoint")
        if not 0 <= self.operating_cost <= cost_cap or self.evaluation_cost <= 0:
            raise ValueError("Cost outside preregistered bounds")


@dataclass(frozen=True)
class Config:
    min_success: float = 0.80
    max_incorrect_accept: float = 0.10
    max_operating_cost: float = 0.60
    cost_cap: float = 1.0
    delta: float = 0.05
    initial_n: int = 5
    # Reserved upper bound on the charge for a complete task cluster.
    evaluation_cap: float = 1.0

    def __post_init__(self):
        if not all(isfinite(v) for v in asdict(self).values()):
            raise ValueError("Non-finite configuration")
        if not (0 < self.min_success < 1 and 0 < self.max_incorrect_accept < 1):
            raise ValueError("Risk thresholds must be strictly between zero and one")
        if not (0 < self.delta < 1 and self.cost_cap > 0 and
                0 < self.max_operating_cost < self.cost_cap):
            raise ValueError("Invalid confidence or operating cost limits")
        if self.initial_n < 1 or not isinstance(self.initial_n, int) or self.evaluation_cap <= 0:
            raise ValueError("Invalid initialization or reservation")


def radius(n, policies, delta, sequential=True):
    """Two-sided Hoeffding + union bound over K policies, 3 metrics and n.

    alpha_(policy,metric,n) = delta / (3 K n(n+1)); sum 1/n(n+1)=1.
    Assumes independent task clusters sampled from a fixed target distribution.
    """
    if n == 0:
        return 1.0
    looks = n * (n + 1) if sequential else 1
    return min(1.0, sqrt(log(6 * policies * looks / delta) / (2 * n)))


def summarize(observations, cfg, policies, sequential=True):
    n = len(observations)
    totals = [sum(getattr(o, key) for o in observations)
              for key in ('success', 'incorrect_accept', 'operating_cost')]
    return summarize_totals(n, totals, cfg, policies, sequential)


def summarize_totals(n, totals, cfg, policies, sequential=True):
    r = radius(n, policies, cfg.delta, sequential)
    means = [v/n if n else 0.0 for v in totals]
    scales = [1.0, 1.0, cfg.cost_cap]
    intervals = [(max(0.0, m - r*s), min(s, m + r*s))
                 for m, s in zip(means, scales)] if n else [(0.0, s) for s in scales]
    return {"n": n, "means": means, "intervals": intervals, "radius": r}


def status(summary, cfg):
    s, e, c = summary['intervals']
    if s[0] >= cfg.min_success and e[1] <= cfg.max_incorrect_accept and c[1] <= cfg.max_operating_cost:
        return 'eligible'
    if s[1] < cfg.min_success or e[0] > cfg.max_incorrect_accept or c[0] > cfg.max_operating_cost:
        return 'ineligible'
    return 'uncertain'


def ltt_pvalue(summary, cfg):
    """Fixed-sample LTT instantiation: Hoeffding p-values; intersection-union.

    Null: at least one of 3 risk limits fails. max(p_j) is valid for this
    union null; Bonferroni across policies controls erroneous eligibility.
    This is NOT a reproduction of adaptive LTT or its e-process algorithm.
    """
    n = summary['n']
    if not n:
        return 1.0
    s, e, c = summary['means']
    risks = [1-s, e, c/cfg.cost_cap]
    limits = [1-cfg.min_success, cfg.max_incorrect_accept,
              cfg.max_operating_cost/cfg.cost_cap]
    return max(exp(-2*n*max(0.0, limit-risk)**2)
               for risk, limit in zip(risks, limits))


def select(streams, cfg, budget, strategy='adaptive'):
    """Replay preshuffled task-cluster streams. No held-out observations allowed.

    All methods reserve the same per-cluster cap before observing a label.
    LTT uses a fixed sample size determined by the cap, not observed costs.
    Others can spend refunded reservation on later observations.
    """
    if strategy not in {'adaptive', 'uniform', 'point', 'ltt'}:
        raise ValueError('Unknown selector')
    if not isfinite(budget) or budget < 0 or not streams:
        raise ValueError('Invalid budget or empty policies')
    names = sorted(streams)
    k = len(names)
    for stream in streams.values():
        for observation in stream:
            observation.validate(cfg.cost_cap)
            if observation.evaluation_cost > cfg.evaluation_cap:
                raise ValueError('Evaluation charge exceeds reserved cap')
    seen = {name: [] for name in names}
    totals = {name: [0., 0., 0.] for name in names}
    charges = {name: 0. for name in names}
    spent = 0.0
    trace = []
    fixed_n = min(int(budget // (k * cfg.evaluation_cap)), min(map(len, streams.values())))
    stop = 'budget_or_stream_exhausted'
    while True:
        summaries = {p: summarize_totals(len(seen[p]), totals[p], cfg, k, strategy != 'ltt') for p in names}
        states = {p: status(summaries[p], cfg) for p in names}
        # Finish equal initialization before permitting an early decision.
        initialized = all(len(seen[p]) >= cfg.initial_n for p in names)
        if strategy in {'adaptive', 'uniform'} and initialized:
            if 'eligible' in states.values():
                stop = 'first_certified_eligibility'
                break
            if all(x == 'ineligible' for x in states.values()):
                stop = 'all_excluded'
                break
        if strategy == 'ltt':
            available = [p for p in names if len(seen[p]) < fixed_n]
        else:
            available = [p for p in names if len(seen[p]) < len(streams[p])]
        if not available or spent + cfg.evaluation_cap > budget + 1e-12:
            break
        initial = [p for p in available if len(seen[p]) < cfg.initial_n]
        if initial:
            chosen = min(initial, key=lambda p: (len(seen[p]), p))
        elif strategy == 'adaptive':
            active = [p for p in available if states[p] != 'ineligible']
            if not active:
                break
            thresholds = [cfg.min_success, cfg.max_incorrect_accept,
                          cfg.max_operating_cost/cfg.cost_cap]
            def priority(p):
                sm = summaries[p]
                means = sm['means'][:2] + [sm['means'][2]/cfg.cost_cap]
                # Prioritize interval-width reduction relative to distance to
                # the closest eligibility boundary and observed test expense.
                gain = max(0.0, sm['radius'] - radius(sm['n']+1, k, cfg.delta))
                margin = min(abs(a-b) for a, b in zip(means, thresholds))
                charge = charges[p]/len(seen[p])
                return gain / ((margin + 0.01) * max(charge, 1e-9))
            chosen = max(active, key=lambda p: (priority(p), -len(seen[p]), p))
        else:
            chosen = min(available, key=lambda p: (len(seen[p]), p))
        observation = streams[chosen][len(seen[chosen])]
        seen[chosen].append(observation)
        for j, value in enumerate((observation.success, observation.incorrect_accept, observation.operating_cost)):
            totals[chosen][j] += value
        charges[chosen] += observation.evaluation_cost
        spent += observation.evaluation_cost
        trace.append(chosen)
    summaries = {p: summarize_totals(len(seen[p]), totals[p], cfg, k, strategy != 'ltt') for p in names}
    states = {p: status(summaries[p], cfg) for p in names}
    if strategy == 'point':
        eligible = [p for p in names if summaries[p]['n'] and
                    summaries[p]['means'][0] >= cfg.min_success and
                    summaries[p]['means'][1] <= cfg.max_incorrect_accept and
                    summaries[p]['means'][2] <= cfg.max_operating_cost]
    elif strategy == 'ltt':
        eligible = [p for p in names if ltt_pvalue(summaries[p], cfg) <= cfg.delta/k]
    else:
        eligible = [p for p in names if states[p] == 'eligible']
    selected = min(eligible, key=lambda p: (summaries[p]['means'][2], p)) if eligible else None
    decision = 'recommend' if selected else ('reject_all' if
        all(v == 'ineligible' for v in states.values()) and strategy != 'point'
        else 'insufficient_evidence')
    return {'decision': decision, 'selected': selected, 'spent': spent, 'strategy': strategy,
            'stop_reason': stop, 'counts': {p: len(seen[p]) for p in names},
            'summaries': summaries, 'allocation': trace,
            'note': 'First eligible stopping; not a certificate of cost optimality.'}
