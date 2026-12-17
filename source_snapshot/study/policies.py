"""Policy executor with injected generator/verifier; does not call any provider.

The runner is domain-independent. Adapters must preserve state across repairs.
Final evaluation is performed separately and cannot influence repair decisions.
"""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class Generation:
    artifact: str
    cost: float
    execution_failed: bool = False


@dataclass(frozen=True)
class Verification:
    accepted: bool
    feedback: str
    cost: float


def run_policy(public_input, policy, generator, verifier, generation_cap, verification_cap, budget):
    repairs={'p0':0,'p1':0,'p2':1,'p3':3}
    if policy not in repairs: raise ValueError('Unknown policy')
    if not all(isfinite(v) and v >= 0 for v in [generation_cap,verification_cap,budget]):
        raise ValueError('Invalid budget')
    spent=0.; feedback=''; artifact=''; trace=[]
    def check_cost(actual, cap):
        if not isfinite(actual) or not 0 <= actual <= cap:
            raise ValueError('Provider exceeded reserved cap; invalidate run')
    for attempt in range(repairs[policy]+1):
        if spent+generation_cap > budget:
            return dict(accepted=False,artifact=artifact,cost=spent,reason='budget',trace=trace)
        generated=generator(public_input,feedback,attempt)
        check_cost(generated.cost,generation_cap)
        spent+=generated.cost; artifact=generated.artifact
        trace.append({'attempt':attempt,'generation_cost':generated.cost})
        if policy=='p0':
            return dict(accepted=not generated.execution_failed,artifact=artifact,cost=spent,
                        reason='execution_failure' if generated.execution_failed else 'unverified',trace=trace)
        if spent+verification_cap > budget:
            return dict(accepted=False,artifact=artifact,cost=spent,reason='budget',trace=trace)
        verified=verifier(public_input,artifact)
        check_cost(verified.cost,verification_cap)
        spent+=verified.cost
        trace[-1]['verification_cost']=verified.cost
        if verified.accepted and not generated.execution_failed:
            return dict(accepted=True,artifact=artifact,cost=spent,reason='verified',trace=trace)
        feedback=verified.feedback
    return dict(accepted=False,artifact=artifact,cost=spent,reason='repairs_exhausted',trace=trace)
