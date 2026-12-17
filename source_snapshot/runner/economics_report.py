"""Scenario estimates only. Never converts released employee time into cash."""
from .common import *
from .reporting import summarize
from study.economics import workflow_cost, roi

def economic_report(run_dir,scenario_path):
    scenarios=read_json(scenario_path);summary=summarize(run_dir);outputs=[]
    if not summary['complete']:raise SetupError('Complete the frozen run before calculating financial scenarios')
    required=['annual_volume','baseline_cash_cost_per_task','non_api_cost_per_task',
      'fallback_cost_per_task','fallback_success_rate','loss_per_failed_task',
      'fixed_investment','additional_pilot_cost','released_capacity_hours']
    if not isinstance(scenarios,list):raise SetupError('Economics input must be a list of explicit scenarios')
    for s in scenarios:
        if not s.get('assumption_source'):raise SetupError('Each scenario needs assumption_source explaining where its numbers come from')
        if any(type(s.get(k))not in [int,float] for k in required):raise SetupError('Fill all economics fields; blank values are not silently treated as zero')
        groups=[g for g in summary['groups'] if g['workflow']==s['workflow'] and g['split']=='heldout']
        if not groups:raise SetupError('Economics requires completed held-out results; feasibility is not used as an ROI estimate')
        calls=[read_json(p) for p in (run_dir/'calls').glob('*.json')]
        m=read_json(run_dir/'manifest.json')
        ids={e['episode_id'] for e in m['schedule'] if e['workflow']==s['workflow'] and e['split']=='pilot'}
        pilot_cost=sum(c['charged_or_reserved_usd'] for c in calls if c['episode'] in ids)+s['additional_pilot_cost']
        for g in groups:
            estimated=workflow_cost(g['mean_operating_api_usd']+s['non_api_cost_per_task'],
              g['correct_accept_rate'],g['incorrect_accept_rate'],s['fallback_cost_per_task'],
              s['fallback_success_rate'],s['loss_per_failed_task'])
            financial=roi(s['annual_volume'],s['baseline_cash_cost_per_task'],estimated['cost_per_task'],
              s['fixed_investment'],pilot_cost,capacity_hours=s['released_capacity_hours'])
            outputs.append({'scenario':s,'policy':g['policy'],'workflow_cost':estimated,'financial':financial,
                            'pilot_api_plus_additional_cost':pilot_cost})
    write_json(run_dir/'economic_inputs.json',scenarios)
    result={'label':'Scenario-based estimates, not realized company ROI. Point estimates; uncertainty sensitivity remains required.',
      'note':'Full all-policy pilot collection cost is included for the workflow. Heldout research evaluation expense is recorded in summary.json but is not treated as ongoing operating expense.',
      'outputs':outputs}
    write_json(run_dir/'economics.json',result);return result
