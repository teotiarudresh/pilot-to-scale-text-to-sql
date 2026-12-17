#!/usr/bin/env python3
"""Additive v2.3 amendment. Run in the ORIGINAL kit directory; no pilot reruns."""
import argparse,hashlib,json,os,sys,zipfile
from pathlib import Path
import confirm_study as old
from runner.common import SetupError,read_json,write_json,file_hash,digest,now
from study.confirmation import lower,upper
from experiment import run_lock

ROOT=Path(__file__).resolve().parent
FOLDER=old.FOLDER
AMEND=FOLDER/'confirmation_amendment.json'
RUBRIC=ROOT/'CONFIRMATION_RUBRIC.md'
ORIGINAL_CHECK=old.checked
ORIGINAL_REPORT=old.report
ORIGINAL_EXPORT=old.export
ORIGINAL_REFERENCE_REVIEW=old.reference_review


def assess_counts(success,errors,n,expected_n=120):
    if type(n)is not int or n<0 or any(type(v)is not int or v<0 for v in [success,errors]) or success+errors>n:raise ValueError('Invalid mutually exclusive counts')
    if expected_n!=120:raise ValueError('Frozen confirmation requires exactly 120 draws')
    if n!=120:return {'decision':'incomplete_no_inference','n':n,'expected_n':120}
    sl=lower(success,n);eu=upper(errors,n)
    return {'decision':'passes_fixed_sample_gates' if sl>=.8 and eu<=.2 else 'not_confirmed','n':n,'correct_accepted':success,'incorrect_accepted':errors,'unresolved':n-success-errors,'success_lower':sl,'incorrect_accept_upper':eu,'joint_confidence_at_least':.95,'min_success':.8,'max_incorrect_accept':.2,'scope':'Frozen benchmark bank; independent stationary draws with replacement assumed. Not production or realized ROI.'}


def no_confirmation_activity(m):
    ids={s['episode_id'] for s in m['schedule'] if s['split']=='confirmation'}
    if any((FOLDER/'episodes'/eid).exists() for eid in ids):raise SetupError('Confirmation episode activity already exists; do not amend after observing confirmation.')
    for path in (FOLDER/'calls').glob('*.json'):
        if read_json(path).get('episode') in ids or read_json(path).get('episode_id') in ids:raise SetupError('Confirmation API activity exists; amendment refused.')
    if (FOLDER/'confirmation.json').exists():raise SetupError('Existing confirmation report requires audit before amendment.')


def prepare():
    with run_lock(FOLDER):
        if AMEND.exists():checked();print('Amendment already frozen; existing study and spending retained.');return
        m=ORIGINAL_CHECK();sel=old.check_selection(m)
        if sel['primary_nomination']['selected']!='p3':raise SetupError('Expected original locked p3 nominee')
        no_confirmation_activity(m)
        record={'amendment_id':'v23-error20-2026-11-03','created_utc':now(),'manifest_hash':m['manifest_hash'],'selection_hash':sel['selection_hash'],'min_success':.8,'max_incorrect_accept':.2,'confirmation_n':120,'per_metric_alpha':.025,'minimum_correct_accepted':105,'maximum_incorrect_accepted':15,'method_note':'We used the pilot to refine the evaluation criteria and fixed an incorrect-acceptance ceiling of 20% for the planned confirmatory evaluation.','historical_provenance':'Replaces the historical 10% requirement after pilot review; historical manifest remains unchanged.','rubric_sha256':file_hash(RUBRIC),'amended_runner_sha256':file_hash(Path(__file__)),'prior_call_hashes':{p.name:file_hash(p) for p in sorted((FOLDER/'calls').glob('*.json'))},'budget_note':'Original $75 shared ledger and $0.25 episode cap retained. No new budget.'}
        record['amendment_hash']=digest(record)
        # Sidecar copies make export self-contained, without touching original source snapshots.
        (FOLDER/'CONFIRMATION_RUBRIC.md').write_bytes(RUBRIC.read_bytes())
        (FOLDER/'confirm_amended_snapshot.py').write_bytes(Path(__file__).read_bytes())
        write_json(AMEND,record)
        print('Prepared replacement 20% rule. Pilot, p3 choice, draws and spending retained. No API calls.')


def checked():
    m=ORIGINAL_CHECK();a=read_json(AMEND);sel=old.check_selection(m)
    if digest({k:v for k,v in a.items() if k!='amendment_hash'})!=a['amendment_hash']:raise SetupError('Amendment changed')
    if a['manifest_hash']!=m['manifest_hash'] or a['selection_hash']!=sel['selection_hash']:raise SetupError('Amendment belongs to different study')
    if (a['min_success'],a['max_incorrect_accept'],a['confirmation_n'],a['per_metric_alpha'])!=(.8,.2,120,.025):raise SetupError('Amended gates changed')
    if file_hash(RUBRIC)!=a['rubric_sha256'] or file_hash(FOLDER/'CONFIRMATION_RUBRIC.md')!=a['rubric_sha256']:raise SetupError('Frozen rubric changed')
    if file_hash(Path(__file__))!=a['amended_runner_sha256'] or file_hash(FOLDER/'confirm_amended_snapshot.py')!=a['amended_runner_sha256']:raise SetupError('Amended runner changed')
    for name,h in a['prior_call_hashes'].items():
        if file_hash(FOLDER/'calls'/name)!=h:raise SetupError('Prior API ledger changed')
    return m


def reference_review(m):
    ORIGINAL_REFERENCE_REVIEW(m)
    path=FOLDER/'confirmation_review.json';template=read_json(path)
    template.update(amendment_hash=read_json(AMEND)['amendment_hash'],rubric_sha256=file_hash(RUBRIC))
    write_json(path,template)


def report(m,reviewed=False):
    checked()
    if reviewed:
        review=read_json(FOLDER/'reviewed_confirmation.json')
        if review.get('amendment_hash')!=read_json(AMEND)['amendment_hash'] or review.get('rubric_sha256')!=file_hash(RUBRIC):raise SetupError('Review must identify this amendment and frozen rubric')
        expected={s['episode_id']:s for s in m['schedule'] if s['split']=='confirmation'}
        for r in review.get('reviews',[]):
            row=expected.get(r.get('episode_id'))
            if row is None or any(r.get(k)!=row[k] for k in ['task_id','draw_index']):raise SetupError('Review task/draw mismatch')
    # The original report validates all scheduled records, policy, review identity and labels.
    result=ORIGINAL_REPORT(m,reviewed=reviewed)
    result.update(amendment_hash=read_json(AMEND)['amendment_hash'],active_max_incorrect_accept=.2,scoring_rubric_sha256=file_hash(RUBRIC),criterion_informed_by_pilot=True)
    write_json(FOLDER/'confirmation.json',result)
    return result


def export(folder):
    checked()
    target=ORIGINAL_EXPORT(folder)
    extra=['confirmation_amendment.json','CONFIRMATION_RUBRIC.md','confirm_amended_snapshot.py']
    # Rebuild rather than append duplicate CHECKSUMS entries. Preserve original export allowlist.
    temp=target.with_suffix('.amended.tmp')
    try:
        with zipfile.ZipFile(target) as src,zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED) as dst:
            hashes={}
            for name in src.namelist():
                if name in ['CHECKSUMS.json','READ_ME_FIRST.txt']:continue
                data=src.read(name);dst.writestr(name,data);hashes[name]=hashlib.sha256(data).hexdigest()
            for name in extra:
                data=(folder/name).read_bytes()
                if any(v and v.encode() in data for v in [os.environ.get('OPENAI_API_KEY'),os.environ.get('GEMINI_API_KEY')]):raise SetupError('Key found in amendment export')
                dst.writestr(name,data);hashes[name]=hashlib.sha256(data).hexdigest()
            dst.writestr('CHECKSUMS.json',json.dumps(hashes,indent=2))
            dst.writestr('READ_ME_FIRST.txt','Amended 20% study. Historical manifest retains earlier settings for provenance; confirmation_amendment.json specifies the active criterion. Automated reference agreement is provisional until review. Upload this entire ZIP.\n')
        temp.replace(target)
    finally:
        if temp.exists():temp.unlink()
    return target


def install():
    old.checked=checked;old.assess_counts=assess_counts;old.report=report;old.export=export;old.reference_review=reference_review


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['prepare','confirm','status','finalize','export']);args=parser.parse_args()
    if sys.version_info[:2] not in [(3,12),(3,13)]:parser.error('Use the original Python 3.12/3.13 environment')
    install()
    try:
        if args.action=='prepare':prepare()
        elif args.action=='confirm':old.run_phase('confirmation')
        elif args.action=='status':
            checked();print(json.dumps({'amendment':{'min_success':.8,'max_incorrect_accept':.2,'required_correct':105,'maximum_errors':15},'run':old.summarize(FOLDER)},indent=2))
        elif args.action=='finalize':
            with run_lock(FOLDER):
                m=checked();print(json.dumps(report(m,reviewed=True),indent=2));print(export(FOLDER))
        else:
            with run_lock(FOLDER):print(export(FOLDER))
    except (SetupError,FileNotFoundError,ValueError,old.BudgetStop,old.ProviderError) as exc:
        print('STOPPED:',exc,file=sys.stderr);return 2
    except KeyboardInterrupt:
        print('Stopped. Resume this same folder with confirm_amended.py confirm.',file=sys.stderr);return 130
    return 0
if __name__=='__main__':sys.exit(main())
