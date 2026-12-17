"""Held-out eligibility labels with ambiguous outcomes retained explicitly."""
from .selection import summarize, status


def assess(streams, cfg, recommended=None):
    if recommended is not None and recommended not in streams:
        raise ValueError('Recommended policy absent from held-out data')
    for observations in streams.values():
        for observation in observations:
            observation.validate(cfg.cost_cap)
    summaries={p:summarize(block,cfg,len(streams),sequential=False) for p,block in streams.items()}
    labels={p:status(s,cfg) for p,s in summaries.items()}
    if recommended is None:
        outcome='no_recommendation'
    else:
        outcome={'eligible':'supported','ineligible':'incorrect','uncertain':'ambiguous'}[labels[recommended]]
    return {'outcome':outcome,'policy_labels':labels,'summaries':summaries,
            'eligible_candidates':[p for p,label in labels.items() if label=='eligible'],
            'note':'Fixed-sample intervals; freeze policies and sample sizes before held-out inspection.'}
