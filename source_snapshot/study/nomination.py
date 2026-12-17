"""Pilot exploration/nomination only. No reliability certificate from pilot data."""
from math import sqrt,log

POLICIES=('p0','p1','p2','p3')

def nominate(rows,budget=5.,method='adaptive',reservation=.25):
    if method not in ('adaptive','uniform','point'):raise ValueError('Unknown pilot method')
    streams={p:sorted([r for r in rows if r['policy']==p],key=lambda r:r['draw_index']) for p in POLICIES}
    if any(not streams[p] for p in POLICIES):raise ValueError('Complete pilot matrix needed')
    if any(r['evaluation_cost']>reservation+1e-9 for r in rows):raise ValueError('Episode exceeds frozen cost allowance')
    seen={p:[] for p in POLICIES};spent=0.;trace=[]
    while spent+reservation<=budget+1e-12:
        available=[p for p in POLICIES if len(seen[p])<len(streams[p])]
        if not available:break
        initial=[p for p in available if len(seen[p])<5]
        if initial:chosen=min(initial,key=lambda p:(len(seen[p]),p))
        elif method in ('uniform','point'):chosen=min(available,key=lambda p:(len(seen[p]),p))
        else:
            def priority(p):
                rr=seen[p];n=len(rr);s=sum(r['accepted'] and r['correct'] for r in rr)/n;e=sum(r['accepted'] and not r['correct'] for r in rr)/n
                # Heuristic uncertainty score, NOT a confidence bound or guarantee.
                return (sqrt(log(n+2)/n)-sqrt(log(n+3)/(n+1)))/((min(abs(s-.8),abs(e-.1))+.05)*max(sum(r['evaluation_cost'] for r in rr)/n,1e-8))
            chosen=max(available,key=lambda p:(priority(p),-len(seen[p]),p))
        row=streams[chosen][len(seen[chosen])];seen[chosen].append(row);spent+=row['evaluation_cost'];trace.append(chosen)
    stats={}
    for p,rr in seen.items():
        n=len(rr)
        stats[p]={'n':n,'success':sum(r['accepted'] and r['correct'] for r in rr)/n if n else None,
          'error':sum(r['accepted'] and not r['correct'] for r in rr)/n if n else None,
          'cost':sum(r['operating_cost'] for r in rr)/n if n else None}
    initialized=all(stats[p]['n']>=5 for p in POLICIES)
    eligible=[p for p in POLICIES if stats[p]['n'] and stats[p]['success']>=.8 and stats[p]['error']<=.1]
    chosen=min(eligible,key=lambda p:(stats[p]['cost'],p)) if initialized and eligible else None
    reason='empirical_gates_met' if chosen else 'initialization_incomplete'
    if initialized and not chosen:
        chosen=min(POLICIES,key=lambda p:(stats[p]['error'],-stats[p]['success'],stats[p]['cost'],p));reason='best_observed_candidate_only_no_pilot_qualification'
    return {'selected':chosen,'nomination_reason':reason,'method':method,'budget':budget,'spent':spent,'reservation_per_episode':reservation,'statistics':stats,'allocation':trace,
        'claim':'Pilot nomination only; confirmation is required before a reliability claim.'}
