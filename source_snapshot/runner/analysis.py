"""Exploratory grouped replay. Does not invent eligibility or enterprise ROI."""
from collections import defaultdict
from .common import *
from study.selection import Config,Observation,select
from study.heldout import assess

def analyze(run_dir):
    m=read_json(run_dir/'manifest.json');cfg=m['config'];setting=cfg['selection']
    rows=[read_json(p) for p in (run_dir/'episodes').glob('*/result.json')]
    # Rates are standardized over sampled groups, with tasks and repeats averaged
    # within each group. This differs from task-weighted descriptive summary.csv.
    answer={'estimand':'Equal-weight sampled scenario/repository/database groups; not task-weighted leaderboard accuracy.',
       'status':'exploratory','cautions':['Group independence is still an assumption, not proved by grouping.',
       'With few groups, inconclusive recommendations are expected.',
       'Support correctness is provisional until human review.',
       'Replay evaluation spend is retrospective; all-policy data collection cost is separately reported.'], 'workflows':{}}
    max_price_in=max(v['input_usd_per_million'] for v in cfg['models'].values())
    max_price_out=max(v['output_usd_per_million'] for v in cfg['models'].values())
    cap_per_call=((cfg['limits']['max_input_bytes']+2048)*max_price_in+cfg['limits']['max_output_tokens']*max_price_out)/1e6
    # Upper bounds from frozen loop/token caps, not maxima fitted to observations.
    max_op_calls=4*(max(cfg['limits']['support_turns'],cfg['limits']['engineering_steps'],1)+1)
    max_all_calls=max_op_calls+3*(4*cfg['limits']['support_turns']+1)+3
    for wf in WORKFLOWS:
        streams={};metadata={};failed=None
        for split in ['pilot','heldout']:
            expected=[s for s in m['schedule'] if s['workflow']==wf and s['split']==split]
            actual=[r for r in rows if r['workflow']==wf and r['split']==split]
            if not expected or {r['episode_id'] for r in actual}!={r['episode_id'] for r in expected}:
                failed='Complete balanced pilot and heldout records required';break
            if any(r['cost_details']['uncertain_charges'] for r in actual):
                failed='Uncertain/retried API charges need accounting review before bounded-cost analysis';break
            group_rows=defaultdict(list)
            for r in actual:group_rows[(r['group_id'],r['policy'])].append(r)
            groups=sorted({r['group_id'] for r in actual},key=lambda g:digest([cfg['seed'],wf,g]))
            streams[split]={p:[] for p in POLICIES}
            largest=0
            for g in groups:
                for p in POLICIES:
                    b=group_rows[(g,p)];n=len(b);largest=max(largest,n)
                    streams[split][p].append(Observation(
                      sum(r['accepted'] and r['correct'] for r in b)/n,
                      sum(r['accepted'] and not r['correct'] for r in b)/n,
                      sum(r['operating_cost'] for r in b)/n,
                      sum(r['evaluation_cost'] for r in b)))
            metadata[split]={'groups':len(groups),'episodes':len(actual),'max_group_policy_episodes':largest}
        if failed:answer['workflows'][wf]={'status':'not_analyzed','reason':failed};continue
        cost_cap=cap_per_call*max_op_calls
        if not 0<setting['max_operating_cost']<cost_cap:
            answer['workflows'][wf]={'status':'not_analyzed','reason':'Economic gate must be below theoretical bounded operating-cost cap'};continue
        c=Config(min_success=setting['min_success'],max_incorrect_accept=setting['max_incorrect_accept'],
          max_operating_cost=setting['max_operating_cost'],delta=setting['delta'],initial_n=setting['initial_n'],
          cost_cap=cost_cap,evaluation_cap=cap_per_call*max_all_calls*metadata['pilot']['max_group_policy_episodes'])
        outputs={}
        for budget in setting['pilot_budgets_usd']:
            outputs[str(budget)]={}
            for method in ['point','uniform','adaptive','ltt']:
                result=select(streams['pilot'],c,budget,method)
                # Inspect concrete selector key, then retain ambiguous heldout labels.
                recommendation=result.get('selected')
                outputs[str(budget)][method]={'pilot':result,'heldout':assess(streams['heldout'],c,recommendation)}
        answer['workflows'][wf]={'status':'exploratory','sampling':metadata,'results':outputs}
    write_json(run_dir/'analysis.json',answer);return answer
