#!/usr/bin/env python3
"""v2.3 analytics: pilot nomination, locked choice, fixed-size confirmation."""
import argparse,getpass,html,importlib.metadata,json,os,platform,sys,time
from pathlib import Path
from runner.common import ROOT,SetupError,BudgetStop,ProviderError,read_json,write_json,digest,file_hash,source_hashes,now
from runner.provider import Client,validate_config,ENDPOINTS
from runner.datasets import tasks,task_id,preflight,snapshot_hashes
from runner.reporting import summarize,export
from runner.analytics_v23 import run as analytics_run
from study.nomination import nominate
from study.confirmation import assess_counts,pass_thresholds
from experiment import run_lock

RUN='v23-analytics-confirmation'
FOLDER=ROOT/'runs'/RUN

def inputs():
    cfg=read_json(ROOT/'config/v23-analytics.json');validate_config(cfg)
    plan=read_json(ROOT/'data/v23_analytics_plan.json')
    if cfg['provider']!='gemini' or cfg['repeats']!=1 or cfg['budget']['max_usd']>75:
        raise SetupError('This design uses Gemini, one execution per draw, and at most $75.')
    if any(v['name']!='gemini-2.5-flash' for v in cfg['models'].values()):raise SetupError('Frozen model is Gemini 2.5 Flash')
    if len(plan['pilot_task_ids'])!=40 or len(set(plan['pilot_task_ids']))!=40 or len(plan['confirmation_draws_with_replacement'])!=120:
        raise SetupError('Frozen design requires 40 unique pilot tasks and 120 confirmation draws')
    bank=set(plan['confirmation_bank_ids']);pilot=set(plan['pilot_task_ids']);excluded=set(plan['excluded_ids'])
    if len(bank)!=len(plan['confirmation_bank_ids']) or bank & pilot or (bank|pilot)&excluded or not set(plan['confirmation_draws_with_replacement'])<=bank:
        raise SetupError('Task-bank overlap or invalid draw')
    if (plan['min_success'],plan['max_incorrect_accept'],plan['delta'],plan['per_metric_alpha'],plan['episode_usd_cap'],plan['primary_replay_budget'])!=(.8,.1,.05,.025,.25,5.):
        raise SetupError('Do not alter the frozen reliability/error/cost gates or primary replay budget')
    return cfg,plan

def packages():return {d.metadata['Name']:d.version for d in importlib.metadata.distributions()}

def schedule(plan):
    items=[]
    for split,ids in [('pilot',plan['pilot_task_ids']),('confirmation',plan['confirmation_draws_with_replacement'])]:
        for draw,tid in enumerate(ids):
            policies=sorted(('p0','p1','p2','p3'),key=lambda p:digest([tid,draw,p])) if split=='pilot' else ['pilot_selected']
            for policy in policies:
                items.append({'workflow':'analytics','split':split,'task_id':tid,'draw_index':draw,'policy':policy,'repeat':0,
                    'episode_id':digest([digest(plan),split,draw,policy])[:24]})
    return items

def prepare():
    cfg,plan=inputs()
    if (FOLDER/'manifest.json').exists():checked();print('Already prepared; existing ledger and draws retained.');return
    if FOLDER.exists():raise SetupError('Incomplete preparation directory exists; inspect it before continuing')
    lookup={task_id('analytics',r):r for r in tasks('analytics')}
    ids=sorted(set(plan['pilot_task_ids']+plan['confirmation_draws_with_replacement']))
    rows=[lookup[t] for t in ids]
    print('Checking',len(rows),'distinct task references; no model calls.',flush=True)
    checks=preflight('analytics',rows,cfg)
    paths=snapshot_hashes('analytics',rows);paths['data/v23_analytics_plan.json']=file_hash(ROOT/'data/v23_analytics_plan.json')
    items=schedule(plan)
    for item in items:item['group_id']=lookup[item['task_id']]['db_id']
    m={'protocol_version':'2.3','schema_version':1,'run_id':RUN,'phase':'study','created_utc':now(),
        'config':cfg,'plan':plan,'schedule':items,'preflight':{'analytics':checks},'source_hashes':source_hashes(),'data_hashes':paths,
        'environment':{'python':sys.version,'platform':platform.platform(),'packages':packages()},
        'limitations':['One fixed benchmark bank; not unseen databases or production.','Independent stationary API executions and IID task draws are assumptions.','Reference-based labels require human review.','Confirmation is fixed at 120 draws; no early success stopping or second nominee.']}
    m['manifest_hash']=digest(m)
    for rel in m['source_hashes']:
        dest=FOLDER/'source_snapshot'/rel;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((ROOT/rel).read_bytes())
    write_json(FOLDER/'manifest.json',m);write_json(FOLDER/'protocol_plan.json',plan)
    write_json(FOLDER/'status.json',{'state':'prepared','updated_utc':now()})
    print('Prepared 160 pilot episodes + 120 confirmation draws. No API charges.')

def checked():
    cfg,plan=inputs();m=read_json(FOLDER/'manifest.json')
    if m.get('manifest_hash')!=digest({k:v for k,v in m.items() if k!='manifest_hash'}):raise SetupError('Manifest was changed')
    if cfg!=m['config'] or plan!=m['plan'] or source_hashes()!=m['source_hashes']:raise SetupError('Frozen configuration, plan or source changed')
    if packages()!=m['environment']['packages']:raise SetupError('Dependencies changed after preparation')
    for rel,h in m['data_hashes'].items():
        if file_hash(ROOT/rel)!=h:raise SetupError('Frozen data changed: '+rel)
    return m

def records(split):
    return sorted([read_json(p) for p in (FOLDER/'episodes').glob('*/result.json') if read_json(p)['split']==split],key=lambda r:(r['draw_index'],r['policy']))

def complete_records(m,split):
    rr=records(split);expected={s['episode_id']:s for s in m['schedule'] if s['split']==split}
    if len(rr)!=len(expected) or {r['episode_id'] for r in rr}!=set(expected):raise SetupError('Complete frozen '+split+' schedule required')
    for r in rr:
        s=expected[r['episode_id']]
        if any(r[k]!=s[k] for k in ['task_id','draw_index','split','episode_id']):raise SetupError('Result/schedule mismatch')
        if split=='pilot' and r['policy']!=s['policy']:raise SetupError('Pilot policy mismatch')
        if type(r['accepted'])is not bool or type(r['correct'])is not bool:raise SetupError('Invalid outcome labels')
    return rr

def selection_value(m):
    rr=complete_records(m,'pilot')
    result=nominate(rr,budget=m['plan']['primary_replay_budget'],method='adaptive')
    hashes={r['episode_id']:file_hash(FOLDER/'episodes'/r['episode_id']/'result.json') for r in rr}
    return {'manifest_hash':m['manifest_hash'],'primary_nomination':result,'pilot_record_hashes':hashes,
        'confirmation_draws_hash':digest(m['plan']['confirmation_draws_with_replacement'])}

def freeze_selection(m):
    value=selection_value(m);value['selection_hash']=digest(value)
    path=FOLDER/'selection.json'
    if path.exists() and read_json(path)!=value:raise SetupError('Selection or pilot records changed; no new nomination allowed')
    if not value['primary_nomination']['selected']:raise SetupError('Pilot budget cannot initialize all candidates; do not run confirmation')
    write_json(path,value)
    rr=complete_records(m,'pilot')
    comparison={str(b):{method:nominate(rr,budget=b,method=method) for method in ['point','uniform','adaptive']} for b in m['plan']['replay_budgets']}
    write_json(FOLDER/'pilot_comparison.json',{'status':'exploratory_nomination_not_certification','results':comparison})
    return value

def check_selection(m):
    saved=read_json(FOLDER/'selection.json');expected=selection_value(m);expected['selection_hash']=digest(expected)
    if saved!=expected:raise SetupError('Locked selection differs from pilot-derived choice')
    return saved

def reference_review(m):
    rr=complete_records(m,'confirmation');lookup={task_id('analytics',r):r for r in tasks('analytics')};esc=html.escape
    template={'manifest_hash':m['manifest_hash'],'selection_hash':read_json(FOLDER/'selection.json')['selection_hash'],
        'instructions':'Review EVERY draw. Keep raw labels. Fill reviewer_correct as boolean, reviewer_id, date, and reason. Resolve ambiguous reference semantics explicitly; do not drop unfavorable draws. No prompt tuning or additional confirmation testing.',
        'reviews':[{'episode_id':r['episode_id'],'task_id':r['task_id'],'draw_index':r['draw_index'],'reviewer_correct':None,'reviewer_id':'','date':'','reason':''} for r in rr]}
    if not (FOLDER/'confirmation_review.json').exists():write_json(FOLDER/'confirmation_review.json',template)
    parts=['<!doctype html><meta charset="utf-8"><title>Confirmation review</title><style>body{max-width:1000px;margin:30px auto;font:16px/1.5 system-ui}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#eee;padding:12px}details{margin:18px 0}</style><h1>Analytics confirmation review</h1><p>Review semantic correctness against the question and database; the supplied reference is not automatically ground truth. Record each decision in a copy of confirmation_review.json named reviewed_confirmation.json. No labels are saved by this HTML.</p>']
    for r in rr:
        row=lookup[r['task_id']]
        parts.append('<details><summary>Draw '+str(r['draw_index'])+' | task '+esc(r['task_id'])+' | '+esc(r['episode_id'])+'</summary><pre>'+esc(json.dumps({'question':row['question'],'evidence':row.get('evidence',''),'database':row['db_id'],'candidate_sql':r['artifact'],'reference_sql':row['SQL'],'accepted':r['accepted'],'automated_correct':r['correct'],'evaluator':r['evaluator']},indent=2))+'</pre></details>')
    (FOLDER/'reference_review.html').write_text('\n'.join(parts))

def report(m,reviewed=False):
    rr=records('confirmation');result={'status':'incomplete_no_inference','completed':len(rr),'required':120}
    if len(rr)!=120:
        write_json(FOLDER/'confirmation.json',result);return result
    rr=complete_records(m,'confirmation');sel=check_selection(m)
    if any(r['policy']!=sel['primary_nomination']['selected'] for r in rr):raise SetupError('Confirmation uses a different policy')
    labels={r['episode_id']:r['correct'] for r in rr}
    if reviewed:
        review=read_json(FOLDER/'reviewed_confirmation.json')
        if review['manifest_hash']!=m['manifest_hash'] or review['selection_hash']!=sel['selection_hash']:raise SetupError('Review identifies a different study')
        entries=review['reviews'];byid={r['episode_id']:r for r in entries}
        if len(entries)!=120 or set(byid)!=set(labels):raise SetupError('All 120 draws need exactly one review decision')
        for eid,r in byid.items():
            if type(r['reviewer_correct'])is not bool or not all(isinstance(r.get(k),str) and r[k].strip() for k in ['reviewer_id','date','reason']):raise SetupError('Review decisions, attribution, dates and reasons are required')
            labels[eid]=r['reviewer_correct']
    counts=assess_counts(sum(r['accepted'] and labels[r['episode_id']] for r in rr),sum(r['accepted'] and not labels[r['episode_id']] for r in rr),len(rr))
    result={'status':'reviewed_confirmation' if reviewed else 'provisional_reference_agreement_only',
        'selected_policy':sel['primary_nomination']['selected'],'inference':counts,
        'labels_source':'recorded_human_adjudication' if reviewed else 'supplied_reference_SQL',
        'reviewer_accuracy_limitation':'Human labels are assumed correct for inference; review is not itself proof of independence, blinding or validity.',
        'reviewed_labels_sha256':file_hash(FOLDER/'reviewed_confirmation.json') if reviewed else None,
        'unknown_charge_reservations':sum(read_json(p)['charged_or_reserved_usd'] for p in (FOLDER/'calls').glob('*.json') if read_json(p)['status']!='ok'),
        'operating_cap_usd_per_episode':.25,'production_ROI_claim':False}
    write_json(FOLDER/'confirmation.json',result);reference_review(m);return result

def run_phase(phase):
    m=checked();cfg=m['config'];lookup={task_id('analytics',r):r for r in tasks('analytics')}
    sel=check_selection(m) if phase=='confirmation' else None
    _,key_env=ENDPOINTS[cfg['provider']]
    if not os.environ.get(key_env):os.environ[key_env]=getpass.getpass(key_env+' (hidden, not saved): ')
    if not os.environ[key_env]:raise SetupError('API key cannot be empty')
    with run_lock(FOLDER):
        client=Client(cfg,FOLDER)
        items=[s for s in m['schedule'] if s['split']==phase]
        try:
            for index,item in enumerate(items,1):
                folder=FOLDER/'episodes'/item['episode_id'];dest=folder/'result.json'
                if dest.exists():continue
                folder.mkdir(parents=True,exist_ok=True)
                client.start(item['episode_id']);policy=sel['primary_nomination']['selected'] if sel else item['policy']
                print(f'{phase} {index}/{len(items)} task={item["task_id"]} {policy} | total reserved/spent ${client.spent():.4f}',flush=True)
                started=time.monotonic()
                try:
                    result=analytics_run(lookup[item['task_id']],policy,client,cfg)
                    cost=client.costs(item['episode_id'])
                    result.update(item,policy=policy,evidence='benchmark',operating_cost=cost['operating_api_usd'],evaluation_cost=cost['evaluation_api_usd'],cost_details=cost,
                        provider=cfg['provider'],models=cfg['models'],elapsed_seconds_this_invocation=time.monotonic()-started,finished_utc=now())
                    if result['evaluation_cost']>.25+1e-9:raise SetupError('Per-episode accounting cap exceeded; stop and reconcile')
                    write_json(dest,result)
                except BaseException as exc:
                    write_json(folder/'error.json',{'error_type':type(exc).__name__,'message':str(exc),'updated_utc':now(),'counted_as_model_failure':False});raise
            if phase=='pilot':
                selection=freeze_selection(m)
                print('Locked pilot nominee:',selection['primary_nomination']['selected'],selection['primary_nomination']['nomination_reason'])
            else:report(m)
            write_json(FOLDER/'status.json',{'state':'requested_split_complete','split':phase,'updated_utc':now()})
        except BaseException as exc:
            write_json(FOLDER/'status.json',{'state':'stopped','split':phase,'error_type':type(exc).__name__,'message':str(exc),'updated_utc':now()});raise
        finally:
            print('Export:',export(FOLDER))


def main():
    parser=argparse.ArgumentParser(description='v2.3: analytics pilot nomination and fixed-policy confirmation. No guaranteed positive result.')
    parser.add_argument('action',choices=['plan','prepare','pilot','confirm','status','export','finalize'])
    args=parser.parse_args()
    if sys.version_info[:2] not in [(3,12),(3,13)]:parser.error('Use Python 3.12 or 3.13')
    try:
        if args.action=='plan':
            cfg,p=inputs();print(json.dumps({'pilot_episodes':160,'confirmation_draws':120,'confirmation_unique_tasks':len(set(p['confirmation_draws_with_replacement'])),'confirmation_bank_size':len(p['confirmation_bank_ids']),'API_allocation':cfg['budget']['max_usd'],'pass_counts':pass_thresholds(),'target':p['target']},indent=2))
        elif args.action=='prepare':prepare()
        elif args.action in ('pilot','confirm'):run_phase('pilot' if args.action=='pilot' else 'confirmation')
        elif args.action=='status':
            print(json.dumps(summarize(FOLDER),indent=2))
        elif args.action=='export':print(export(FOLDER))
        elif args.action=='finalize':
            m=checked();print(json.dumps(report(m,reviewed=True),indent=2));print(export(FOLDER))
    except (SetupError,BudgetStop,ProviderError,FileNotFoundError,ValueError) as exc:
        print('STOPPED:',exc,file=sys.stderr);return 2
    except KeyboardInterrupt:
        print('Stopped. Resume the same phase and directory; no new budget.',file=sys.stderr);return 130
    return 0

if __name__=='__main__':sys.exit(main())
