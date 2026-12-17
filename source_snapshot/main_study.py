#!/usr/bin/env python3
"""Three fixed-name, separately budgeted workflows; no API key stored here."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from runner.common import ROOT, SetupError, read_json, digest, source_hashes
from runner.provider import validate_config
from runner.datasets import select_tasks, task_id, group_id

PROFILES = {
    'support': {'cap': 28, 'pilot': 15, 'heldout': 15},
    'engineering': {'cap': 65, 'pilot': 8, 'heldout': 7},
    'analytics': {'cap': 7, 'pilot': 15, 'heldout': 15},
}

def run_name(workflow):
    return 'v22-main-' + workflow

def load_profile(workflow):
    cfg = read_json(ROOT/'config'/('main-'+workflow+'.json'))
    validate_config(cfg)
    profile = PROFILES[workflow]
    if cfg['budget']['max_usd'] > profile['cap']:
        raise SetupError(f"{workflow} allocation cannot exceed ${profile['cap']}; all allocations total $100.")
    if cfg['repeats'] != 2 or cfg['seed'] != 20261013:
        raise SetupError('This release freezes two repetitions and the existing partition seed.')
    if cfg['study_task_counts'] != {s: profile[s] for s in ('pilot','heldout')}:
        raise SetupError('Task counts differ from the frozen budget-study design.')
    if cfg['provider'] != 'gemini' or any(m['name'] != 'gemini-2.5-flash' for m in cfg['models'].values()):
        raise SetupError('This budget plan uses Gemini 2.5 Flash. Other providers need a separately costed design.')
    if not cfg['protocol_reviewed']:
        raise SetupError('Study protocol flag is false. Read STUDY_PROTOCOL.md before preparation.')
    return cfg

def task_plan(workflow, cfg):
    result = {}
    seen = set()
    for split, n in cfg['study_task_counts'].items():
        rows = select_tasks(workflow, split, n, cfg['seed'])
        groups = {group_id(workflow, row) for row in rows}
        if seen & groups:
            raise SetupError('Pilot/heldout group overlap')
        seen |= groups
        result[split] = {'tasks':len(rows), 'groups':len(groups), 'episodes':len(rows)*4*cfg['repeats'],
            'task_ids':[task_id(workflow,row) for row in rows], 'group_ids':sorted(groups)}
    return result

def checked_manifest(workflow, cfg):
    path=ROOT/'runs'/run_name(workflow)/'manifest.json'
    m=read_json(path)
    if m.get('manifest_hash') != digest({k:v for k,v in m.items() if k!='manifest_hash'}):
        raise SetupError('Frozen manifest is damaged or edited.')
    if m['config'] != cfg or m['source_hashes'] != source_hashes():
        raise SetupError('Configuration/source changed since preparation. Restore the frozen files; do not create a second paid run.')
    if m['phase']!='study' or {s['workflow'] for s in m['schedule']}!={workflow}:
        raise SetupError('Wrong workflow or phase in the fixed run directory.')
    expected={(split,tid,p,rep) for split,info in task_plan(workflow,cfg).items()
              for tid in info['task_ids'] for p in ('p0','p1','p2','p3') for rep in range(2)}
    actual=[(s['split'],s['task_id'],s['policy'],s['repeat']) for s in m['schedule']]
    if len(actual)!=len(expected) or set(actual)!=expected:
        raise SetupError('Schedule does not match the frozen study plan.')
    return m

def invoke(*args):
    subprocess.run([sys.executable,str(ROOT/'experiment.py'),*args],cwd=ROOT,check=True)

def prepare_workflow(workflow):
    cfg=load_profile(workflow)
    if (ROOT/'runs'/run_name(workflow)/'manifest.json').exists():
        checked_manifest(workflow,cfg)
        print('Already prepared. Existing run and budget retained.');return
    invoke('prepare','--config',str(ROOT/'config'/('main-'+workflow+'.json')),
           '--run',run_name(workflow),'--phase','study','--workflows',workflow)
    checked_manifest(workflow,cfg)

def run_workflow(workflow):
    cfg=load_profile(workflow);checked_manifest(workflow,cfg)
    # One manifest and ledger covers BOTH stages; the heldout command checks pilot completion.
    try:
        invoke('run','--run',run_name(workflow),'--split','pilot')
        invoke('run','--run',run_name(workflow),'--split','heldout')
        invoke('analyze','--run',run_name(workflow))
    finally:
        invoke('export','--run',run_name(workflow))

def status():
    total=0
    for wf in PROFILES:
        folder=ROOT/'runs'/run_name(wf)
        calls=[read_json(p) for p in (folder/'calls').glob('*.json')]
        spent=sum(c['charged_or_reserved_usd'] for c in calls);total+=spent
        done=len(list((folder/'episodes').glob('*/result.json')))
        expected=(PROFILES[wf]['pilot']+PROFILES[wf]['heldout'])*8
        print(f'{wf}: {done}/{expected} episodes | charged/reserved estimate ${spent:.4f} | allocation ${PROFILES[wf]["cap"]}')
    print(f'Total across these three folders: ${total:.4f} / $100 local allocation. Check provider billing separately.')

def main(argv=None):
    parser=argparse.ArgumentParser(description='Budget study: three separate workflows, $100 total local allocation.')
    parser.add_argument('action',choices=['plan','prepare','run','export','status'])
    parser.add_argument('workflow',nargs='?',choices=list(PROFILES))
    args=parser.parse_args(argv)
    if sys.version_info[:2] not in [(3,12),(3,13)]:
        parser.error('Use Python 3.12 or 3.13.')
    if args.action in ('prepare','run','export') and not args.workflow:
        parser.error('Specify support, engineering or analytics.')
    try:
        if args.action=='plan':
            for wf in ([args.workflow] if args.workflow else PROFILES):
                cfg=load_profile(wf)
                print(json.dumps({'workflow':wf,'run':run_name(wf),'cap_usd':cfg['budget']['max_usd'],
                    'plan':task_plan(wf,cfg)},indent=2))
        elif args.action=='status':status()
        elif args.action=='prepare':prepare_workflow(args.workflow)
        elif args.action=='run':run_workflow(args.workflow)
        elif args.action=='export':invoke('export','--run',run_name(args.workflow))
    except (SetupError,FileNotFoundError,ValueError) as exc:
        print('STOPPED:',exc,file=sys.stderr);return 2
    except subprocess.CalledProcessError as exc:
        print('Stopped. Keep the existing folder and ledger. Upload the partial ZIP if a budget/preflight error persists.',file=sys.stderr)
        return exc.returncode
    except KeyboardInterrupt:
        print('Interrupted. Resume the SAME workflow command; do not create another run.',file=sys.stderr);return 130
    return 0

if __name__=='__main__':
    print('The v22 launcher is historical in this release. Use: python confirm_study.py --help'); sys.exit(2)
