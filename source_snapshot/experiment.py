#!/usr/bin/env python3
"""Run from any directory: paths resolve relative to this file."""
import argparse, contextlib, getpass, importlib, importlib.metadata, json, os, platform, sys, time
from pathlib import Path
from runner.common import *
from runner.provider import Client, ENDPOINTS, validate_config
from runner.datasets import tasks, task_id, group_id, select_tasks, preflight, snapshot_hashes
from runner.reporting import summarize, export

@contextlib.contextmanager
def run_lock(run_dir):
    path=run_dir/'RUNNING.lock'
    try:fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
    except FileExistsError:raise SetupError('Run already locked. If no experiment is running, remove RUNNING.lock, then resume.')
    os.write(fd,str(os.getpid()).encode());os.close(fd)
    try:yield
    finally:path.unlink(missing_ok=True)

def configuration(args):
    provider=args.provider
    print('Configure API access. No API key is written to disk. Prices must be copied from your provider billing page.')
    model=input('Model ID (exact provider API model name): ').strip()
    budget=float(input('Maximum API budget in USD for this run (example: 25): '))
    ip=float(input('Conservative input price in USD per million tokens: '))
    op=float(input('Conservative output price in USD per million tokens (include reasoning): '))
    cfg=read_json(ROOT/'config'/f'{provider}.example.json')
    cfg['budget']['max_usd']=budget
    for role in cfg['models']:
        cfg['models'][role].update(name=model,input_usd_per_million=ip,output_usd_per_million=op)
    validate_config(cfg);write_json(Path(args.out),cfg);print('Saved',args.out)

def prepare(args):
    cfg=read_json(args.config);validate_config(cfg)
    run_dir=ROOT/'runs'/args.run
    if run_dir.exists():raise SetupError('Run already exists. Resume it, or choose a new run name.')
    workflows=args.workflows.split(',')
    if any(w not in WORKFLOWS for w in workflows) or len(set(workflows))!=len(workflows):raise SetupError('Invalid or duplicate workflow')
    explicit=getattr(args,'task_ids',None)
    if explicit and (args.phase!='feasibility' or len(workflows)!=1):raise SetupError('--task-ids is only for a single-workflow development diagnostic')
    splits={'development':args.tasks} if args.phase=='feasibility' else cfg['study_task_counts']
    if args.phase=='study' and not cfg['protocol_reviewed']:
        raise SetupError('Review STUDY_PROTOCOL.md and set protocol_reviewed=true only after deciding sample sizes, gates and dependence analysis. Start with feasibility.')
    rows_by_split={};schedule=[];checks={};snapshots={}
    for workflow in workflows:
        combined=[]
        for split,count in splits.items():
            if split not in ['development','pilot','heldout'] or type(count)is not int or count<1:raise SetupError('Invalid task counts')
            if explicit:
                from runner.datasets import select_development_ids
                rows=select_development_ids(workflow,explicit.split(','),cfg['seed'])
            else:rows=select_tasks(workflow,split,count,cfg['seed'])
            rows_by_split[(workflow,split)]=rows;combined+=rows
            for row in rows:
                for repeat in range(cfg['repeats']):
                    # Randomize policy order per task/repetition, using only IDs.
                    policies=sorted(POLICIES,key=lambda p:digest([cfg['seed'],workflow,task_id(workflow,row),repeat,p]))
                    for policy in policies:
                        schedule.append({'workflow':workflow,'split':split,'task_id':task_id(workflow,row),
                          'group_id':group_id(workflow,row),'policy':policy,'repeat':repeat,
                          'episode_id':digest([workflow,split,task_id(workflow,row),policy,repeat])[:24]})
        print('Checking',workflow,len(combined),'tasks without calling a model...',flush=True)
        checks[workflow]=preflight(workflow,combined,cfg)
        snapshots.update(snapshot_hashes(workflow,combined))
    manifest={'protocol_version':'2.2','task_selection':'explicit_development_diagnostic' if explicit else 'default', 'engineering_sampling':'explicit_development_ids' if explicit else 'seeded_repository_round_robin', 'schema_version':1,'run_id':args.run,'phase':args.phase,'created_utc':now(),'config':cfg,
      'schedule':schedule,'preflight':checks,'source_hashes':source_hashes(),'data_hashes':snapshots,
      'environment':{'python':sys.version,'platform':platform.platform(),'packages':{d.metadata['Name']:d.version for d in importlib.metadata.distributions()}},
      'limitations':['Data splits are deterministic groups, not externally preregistered. Near-duplicate audit remains required.',
      'There are only 11 database groups and a small number of repository groups. Task-level IID certification is not justified automatically.',
      'Custom support orchestrator and policy judge; custom SWE retrieval agent; not leaderboard-comparable results.']}
    manifest['manifest_hash']=digest(manifest)
    for rel,h in manifest['source_hashes'].items():
        dest=run_dir/'source_snapshot'/rel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((Path(__file__).resolve().parent/rel).read_bytes())
    write_json(run_dir/'manifest.json',manifest);write_json(run_dir/'status.json',{'state':'prepared','updated_utc':now()})
    print('Prepared',len(schedule),'episodes. No paid requests made. Run:',args.run)

def execute(args):
    run_dir=ROOT/'runs'/args.run;manifest=read_json(run_dir/'manifest.json');cfg=manifest['config']
    if manifest.get('manifest_hash')!=digest({k:v for k,v in manifest.items() if k!='manifest_hash'}):
        raise SetupError('Frozen manifest was edited or damaged. Prepare a new run.')
    installed={d.metadata['Name']:d.version for d in importlib.metadata.distributions()}
    if installed!=manifest['environment']['packages']:
        raise SetupError('Python dependencies changed after preparation. Restore them or prepare a new run.')
    if manifest['source_hashes']!=source_hashes():raise SetupError('Runner source changed after preparation. Make a new run.')
    for rel,h in manifest['data_hashes'].items():
        if file_hash(ROOT/rel)!=h:raise SetupError('Frozen data changed: '+rel)
    schedule=[s for s in manifest['schedule'] if args.split=='all' or s['split']==args.split]
    if not schedule:raise SetupError('No scheduled tasks for this split')
    if manifest['phase']=='study' and args.split=='all':raise SetupError('Run study pilot first, then heldout explicitly. Do not inspect heldout to tune the method.')
    if args.split=='heldout':
        required=[s for s in manifest['schedule'] if s['split']=='pilot']
        if not required or not all((run_dir/'episodes'/s['episode_id']/'result.json').exists() for s in required):
            raise SetupError('Complete the frozen pilot schedule before running heldout')
    _,key_env=ENDPOINTS[cfg['provider']]
    if not os.environ.get(key_env):os.environ[key_env]=getpass.getpass(key_env+' (hidden, not saved): ')
    if not os.environ[key_env]:raise SetupError('API key cannot be empty')
    lookup={w:{task_id(w,r):r for r in tasks(w)} for w in WORKFLOWS}
    with run_lock(run_dir):
        client=Client(cfg,run_dir)
        try:
            for index,item in enumerate(schedule,1):
                episode_dir=run_dir/'episodes'/item['episode_id'];target=episode_dir/'result.json'
                if target.exists():continue
                episode_dir.mkdir(parents=True,exist_ok=True)
                client.start(item['episode_id']);row=lookup[item['workflow']][item['task_id']]
                started=time.monotonic();workflow_path=episode_dir/'workflow.json'
                print(f"{index}/{len(schedule)} {item['workflow']} task={item['task_id']} {item['policy']} repeat={item['repeat']} | reserved/spent ${client.spent():.4f}",flush=True)
                try:
                    module=importlib.import_module('runner.'+item['workflow'])
                    if workflow_path.exists():result=read_json(workflow_path)
                    else:
                        result=module.run(row,item['policy'],client,cfg);write_json(workflow_path,result)
                    if item['workflow']=='engineering':
                        image=next(p['image_digest'] for p in manifest['preflight']['engineering'] if p['task_id']==item['task_id'])
                        result=module.evaluate_episode(row,result,episode_dir,image_digest=image)
                    costs=client.costs(item['episode_id'])
                    if item['workflow']=='engineering':result.setdefault('diagnostics',{})['truncated_calls']=costs['truncated_calls']
                    result.update(item,evidence='benchmark',operating_cost=costs['operating_api_usd'],
                      evaluation_cost=costs['evaluation_api_usd'],cost_details=costs,
                      elapsed_seconds_this_invocation=time.monotonic()-started,finished_utc=now(),
                      provider=cfg['provider'],models=cfg['models'])
                    if type(result['correct'])is not bool:raise SetupError('Evaluator did not provide a boolean correctness label')
                    write_json(target,result)
                except Exception as e:
                    write_json(episode_dir/'error.json',{'error_type':type(e).__name__,'message':str(e),'updated_utc':now(),'counted_as_model_failure':False});raise
            write_json(run_dir/'status.json',{'state':'requested_split_complete','split':args.split,'updated_utc':now()})
        except (Exception,KeyboardInterrupt) as e:
            write_json(run_dir/'status.json',{'state':'stopped','error_type':type(e).__name__,'message':str(e),'updated_utc':now()});raise
        finally:summarize(run_dir)
    print('Completed requested split. Export with: python experiment.py export --run',args.run)

def doctor(args):
    print('Python:',platform.python_version(),'| folder:',ROOT)
    print('Use Python 3.12 or 3.13.' )
    for w in WORKFLOWS:print(w,len(tasks(w)),'task definitions')
    print('SQLite snapshots:',len(list((ROOT/'data/bird_databases').rglob('*.sqlite'))))
    for package in ['pydantic','docstring_parser','deepdiff','loguru','addict','swebench']:
        print(package, 'installed' if importlib.util.find_spec(package) else 'not installed')
    import shutil
    print('Docker:',shutil.which('docker') or 'not installed (needed only for engineering)')
    print('No API key read; no API request made.')

def main():
    if sys.version_info[:2] not in [(3,12),(3,13)]:
        print('Use Python 3.12 or 3.13 for the pinned support dependencies.',file=sys.stderr);return 2
    ap=argparse.ArgumentParser(description='Pilot-to-scale public benchmark experiment kit')
    sub=ap.add_subparsers(dest='command',required=True)
    p=sub.add_parser('configure');p.add_argument('--provider',choices=['openai','gemini'],required=True);p.add_argument('--out',default=str(ROOT/'config/local.json'))
    p=sub.add_parser('doctor')
    p=sub.add_parser('prepare');p.add_argument('--config',type=Path,required=True);p.add_argument('--run',required=True)
    p.add_argument('--phase',choices=['feasibility','study'],default='feasibility');p.add_argument('--tasks',type=int,default=3)
    p.add_argument('--workflows',default='support,engineering,analytics')
    p.add_argument('--task-ids',help='Comma-separated eligible development IDs; diagnostic only, overrides --tasks')
    p=sub.add_parser('run');p.add_argument('--run',required=True);p.add_argument('--split',choices=['all','development','pilot','heldout'],default='all')
    for cmd in ['summary','analyze','export']:
        p=sub.add_parser(cmd);p.add_argument('--run',required=True)
    p=sub.add_parser('economics');p.add_argument('--run',required=True);p.add_argument('--scenarios',type=Path,required=True)
    p=sub.add_parser('export-all')
    args=ap.parse_args()
    if hasattr(args,'run') and (not args.run or not all(c.isalnum() or c in '-_' for c in args.run)):
        ap.error('Run name must contain only letters, digits, hyphens or underscores')
    try:
        if args.command=='configure':configuration(args)
        elif args.command=='doctor':doctor(args)
        elif args.command=='prepare':prepare(args)
        elif args.command=='run':execute(args)
        elif args.command=='summary':print(json.dumps(summarize(ROOT/'runs'/args.run),indent=2))
        elif args.command=='analyze':
            from runner.analysis import analyze
            print(json.dumps(analyze(ROOT/'runs'/args.run),indent=2))
        elif args.command=='economics':
            from runner.economics_report import economic_report
            print(json.dumps(economic_report(ROOT/'runs'/args.run,args.scenarios),indent=2))
        elif args.command=='export-all':
            import zipfile
            runs=sorted(p.parent for p in (ROOT/'runs').glob('*/manifest.json'))
            if not runs:raise SetupError('No prepared runs to export')
            files=[export(r) for r in runs]
            target=ROOT/'exports/all-results-upload.zip'
            with zipfile.ZipFile(target,'w',zipfile.ZIP_STORED) as z:
                for p in files:z.write(p,p.name)
            print(target)
        else:print(export(ROOT/'runs'/args.run))
    except (SetupError,BudgetStop,ProviderError,FileNotFoundError,ValueError) as e:
        print(f'STOPPED: {e}',file=sys.stderr);return 2
    except KeyboardInterrupt:print('Stopped. Completed requests and episodes are saved.',file=sys.stderr);return 130
    return 0
if __name__=='__main__':sys.exit(main())
