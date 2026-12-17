import csv, io, statistics, zipfile, platform, subprocess, sys
from collections import defaultdict
from .common import *

def summarize(run_dir):
    manifest=read_json(run_dir/'manifest.json')
    rows=[read_json(p) for p in sorted((run_dir/'episodes').glob('*/result.json'))]
    out={'run_id':run_dir.name,'phase':manifest['phase'],'prepared_episodes':len(manifest['schedule']),
         'completed_episodes':len(rows),'complete':len(rows)==len(manifest['schedule']),
         'groups':[],'limitations':[
        'Feasibility output alone does not finalize the paper.',
        'Support labels include an automated judge and need human auditing.',
        'Costs are token-usage estimates at configured prices; compute/labor are not observed dollar costs.',
        'Task repeats are clustered. Tasks sharing repositories/databases/scenarios may remain dependent.',
        'No measured enterprise ROI or production-reliability claim follows from these public benchmarks.']}
    groups=defaultdict(list)
    for r in rows:groups[(r['workflow'],r['split'],r['policy'])].append(r)
    for (wf,split,policy),block in sorted(groups.items()):
        n=len(block); accepted=sum(r['accepted'] for r in block)
        successes=sum(r['accepted'] and r['correct'] for r in block)
        wrong=sum(r['accepted'] and not r['correct'] for r in block)
        out['groups'].append({'workflow':wf,'split':split,'policy':policy,'episodes':n,
           'tasks':len({r['task_id'] for r in block}),'correct_accept_rate':successes/n,
           'incorrect_accept_rate':wrong/n,'unresolved_rate':1-accepted/n,
           'conditional_error_if_accepted':wrong/accepted if accepted else None,
           'mean_operating_api_usd':statistics.mean(r['operating_cost'] for r in block),
           'total_evaluation_api_usd':sum(r['evaluation_cost'] for r in block),
           'human_review_episodes':sum(r['human_review_required'] for r in block)})
    calls=[read_json(p) for p in (run_dir/'calls').glob('*.json')]
    out['all_calls_including_incomplete_episodes']=len(calls)
    out['charged_or_reserved_api_usd']=sum(c['charged_or_reserved_usd'] for c in calls)
    out['successful_usage_estimate_usd']=sum(c['charged_or_reserved_usd'] for c in calls if c['status']=='ok')
    out['unknown_charge_reservations_usd']=sum(c['charged_or_reserved_usd'] for c in calls if c['status']!='ok')
    out['truncated_calls']=sum(c.get('finish_reason')=='length' for c in calls)
    out['uncertain_charge_calls']=sum(c['status']!='ok' for c in calls)
    write_json(run_dir/'summary.json',out)
    with (run_dir/'records.jsonl').open('w') as f:
        for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    with (run_dir/'summary.csv').open('w',newline='') as f:
        if out['groups']:
            writer=csv.DictWriter(f,fieldnames=out['groups'][0]);writer.writeheader();writer.writerows(out['groups'])
    with (run_dir/'human_review.csv').open('w',newline='') as f:
        fields=['episode_id','workflow','task_id','policy','repeat','automated_correct','reviewer_correct','reviewer_id','reason']
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for r in rows:
            if r['human_review_required']:
                writer.writerow({**{k:r[k] for k in fields if k in r},'automated_correct':r['correct']})
    write_json(run_dir/'review_instructions.json',{
        'copy_before_editing':'Copy human_review.csv to reviewed_labels.csv; summary generation recreates the blank template.',
        'rule':'Review transcript, policy and evaluator assertions. Complete all support labels, preferably with two independent reviewers; preserve disagreements and adjudication. Never tune prompts from held-out failures.',
        'ingestion':'Upload reviewed_labels.csv with results. This runner does not overwrite automated labels or silently substitute human labels.'})
    return out

def export(run_dir):
    summarize(run_dir)
    # Explicit artifact allowlist. Never zip .env, configuration outside frozen
    # manifest, the user's home folder, repositories, databases or environment.
    allowed=['manifest.json','status.json','summary.json','summary.csv','records.jsonl',
             'human_review.csv','reviewed_labels.csv','review_instructions.json','analysis.json',
             'economic_inputs.json','economics.json','selection.json','confirmation.json','confirmation_review.json','reviewed_confirmation.json','reference_review.html','protocol_plan.json','pilot_comparison.json']
    paths=[run_dir/n for n in allowed if (run_dir/n).exists()]
    paths+=list((run_dir/'calls').glob('*.json'))
    paths+=list((run_dir/'source_snapshot').rglob('*.py'))
    for name in ['result.json','workflow.json','prediction.jsonl','error.json','harness.log']:
        paths+=list((run_dir/'episodes').glob('*/'+name))
    # Keep independent test evidence, but no Docker contents or large caches.
    paths+=list((run_dir/'episodes').glob('*/logs/**/report.json'))
    paths+=list((run_dir/'episodes').glob('*/logs/**/test_output.txt'))
    target=ROOT/'exports'/(run_dir.name+'-upload.zip');target.parent.mkdir(exist_ok=True)
    hashes={};secrets=[os.environ.get(k) for k in ['OPENAI_API_KEY','GEMINI_API_KEY'] if os.environ.get(k)]
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(set(paths)):
            if p.is_symlink():raise SetupError('Refusing to export symlink')
            data=p.read_bytes()
            if any(secret.encode() in data for secret in secrets):raise SetupError('Export stopped: API key found in artifact')
            rel=p.relative_to(run_dir).as_posix();z.writestr(rel,data);hashes[rel]=hashlib.sha256(data).hexdigest()
        z.writestr('CHECKSUMS.json',json.dumps(hashes,indent=2))
        z.writestr('READ_ME_FIRST.txt','Upload this ZIP to the paper-writing chat. It contains benchmark inputs, responses, provisional labels and costs, not an API key. Review human_review.csv and limitations in summary.json. Partial runs are explicitly marked.\n')
    return target
