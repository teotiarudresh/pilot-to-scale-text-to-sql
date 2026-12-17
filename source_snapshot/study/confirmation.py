"""Fixed-sample confirmation of ONE pilot-selected policy.

Exact binomial bounds apply to independent, stationary task draws with replacement
from the declared finite benchmark task bank, not unseen databases or production.
Two one-sided 97.5% limits give at least 95% simultaneous coverage by union bound.
"""
from math import comb, fsum


def cdf(k,n,p):
    if k<0:return 0.0
    if k>=n:return 1.0
    if p==0:return 1.0
    if p==1:return 0.0
    return min(1.0,fsum(comb(n,j)*p**j*(1-p)**(n-j) for j in range(k+1)))


def upper(k,n,alpha=.025):
    if not 0<=k<=n or n<1 or not 0<alpha<1:raise ValueError('Invalid binomial parameters')
    if k==n:return 1.0
    lo,hi=0.,1.
    for _ in range(80):
        mid=(lo+hi)/2
        if cdf(k,n,mid)>alpha:lo=mid
        else:hi=mid
    return hi


def lower(k,n,alpha=.025):
    if not 0<=k<=n or n<1 or not 0<alpha<1:raise ValueError('Invalid binomial parameters')
    return 1-upper(n-k,n,alpha)


def assess_counts(success,errors,n,expected_n=120):
    if type(n)is not int or n<0 or any(type(v)is not int or v<0 for v in [success,errors]) or success+errors>n:
        raise ValueError('Invalid mutually exclusive counts')
    if n!=expected_n:return {'decision':'incomplete_no_inference','n':n,'expected_n':expected_n}
    sl=lower(success,n);eu=upper(errors,n)
    return {'decision':'passes_fixed_sample_gates' if sl>=.8 and eu<=.1 else 'not_confirmed',
        'n':n,'correct_accepted':success,'incorrect_accepted':errors,'unresolved':n-success-errors,
        'success_lower':sl,'incorrect_accept_upper':eu,'joint_confidence_at_least':.95,
        'min_success':.8,'max_incorrect_accept':.1,
        'scope':'Independent stationary draws WITH replacement from the frozen benchmark confirmation bank; not unseen-database or production reliability.',
        'cost_scope':'Operating API cost is bounded by the separate per-episode local cap; no inference about business ROI.'}


def pass_thresholds(n=120):
    return {'n':n,'minimum_correct_accepted':next(k for k in range(n+1) if lower(k,n)>=.8),
        'maximum_incorrect_accepted':max(k for k in range(n+1) if upper(k,n)<=.1)}


def exact_pass_probability(success_probability,error_probability,n=120):
    if not 0<=success_probability<=1 or not 0<=error_probability<=1-success_probability:raise ValueError('Invalid probabilities')
    bounds=pass_thresholds(n);u=1-success_probability-error_probability
    return fsum(comb(n,s)*comb(n-s,e)*success_probability**s*error_probability**e*u**(n-s-e)
        for s in range(bounds['minimum_correct_accepted'],n+1)
        for e in range(min(bounds['maximum_incorrect_accepted'],n-s)+1))
