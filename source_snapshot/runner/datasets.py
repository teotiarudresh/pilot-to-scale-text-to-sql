import io, json, random, re, tarfile, urllib.request
from .common import *
from study.records import partition

TAU_TASKS=ROOT/'vendor/tau2/data/tau2/domains/retail/tasks.json'

def tasks(workflow):
    return read_json({'support':TAU_TASKS,'engineering':ROOT/'data/swe_tasks.json','analytics':ROOT/'data/bird_tasks.json'}[workflow])

def task_id(workflow,row):return str(row[{'support':'id','engineering':'instance_id','analytics':'question_id'}[workflow]])

def group_id(workflow,row):
    # Keep one database/repository in exactly one partition. Retail variants
    # sharing the same scenario (except behavioral task instructions) stay together.
    if workflow=='analytics':return row['db_id']
    if workflow=='engineering':return row['repo']
    scenario=row['user_scenario']['instructions']
    if isinstance(scenario,dict):scenario={k:v for k,v in scenario.items() if k!='task_instructions'}
    return digest(scenario)

def assign(workflow,row,seed): return partition(f'{workflow}:{group_id(workflow,row)}',seed)

def select_tasks(workflow,split,count,seed):
    excluded=read_json(ROOT/'data/exclusions.json')['excluded'][workflow]
    rows=[r for r in tasks(workflow) if assign(workflow,r,seed)==split and task_id(workflow,r) not in excluded]
    rows.sort(key=lambda r:digest([seed,workflow,task_id(workflow,r)]))
    if count>len(rows):raise SetupError(f'{workflow}/{split} has {len(rows)} tasks, fewer than requested {count}')
    if workflow=='engineering':
        # Round-robin over repositories with seeded hash ordering; outcomes and
        # reference patch size never enter selection. Same rule in every split.
        groups={}
        for row in rows:groups.setdefault(group_id(workflow,row),[]).append(row)
        keys=sorted(groups,key=lambda g:digest([seed,workflow,g]))
        ordered=[]
        while any(groups.values()):
            for key in keys:
                if groups[key]:ordered.append(groups[key].pop(0))
        rows=ordered
    return rows[:count]

def select_development_ids(workflow, ids, seed):
    if not ids or len(set(ids))!=len(ids):raise SetupError('Explicit development IDs must be unique and nonempty')
    excluded=read_json(ROOT/'data/exclusions.json')['excluded'][workflow]
    eligible={task_id(workflow,r):r for r in tasks(workflow)
              if assign(workflow,r,seed)=='development' and task_id(workflow,r) not in excluded}
    if any(i not in eligible for i in ids):raise SetupError('Explicit IDs must belong to the eligible development partition')
    return [eligible[i] for i in ids]

def download_repo(row):
    from .engineering import repo_dir
    out=repo_dir(row)
    marker=out/'.snapshot.json'
    if marker.exists():
        saved=read_json(marker)
        if saved['base_commit']!=row['base_commit']:raise SetupError('Wrong repository snapshot')
        return
    url=f"https://codeload.github.com/{row['repo']}/tar.gz/{row['base_commit']}"
    archive=ROOT/'data/repository_archives'/(row['instance_id']+'.tar.gz')
    archive.parent.mkdir(parents=True,exist_ok=True)
    if not archive.exists():
        print('Downloading repository:',row['repo'],row['base_commit'],flush=True)
        req=urllib.request.Request(url,headers={'User-Agent':'pilot-to-scale-research/0.1'})
        temp=archive.with_suffix('.part')
        with urllib.request.urlopen(req,timeout=180) as src,temp.open('wb') as dst:
            total=0
            while block:=src.read(1024*1024):
                total+=len(block)
                if total>300*1024*1024:raise SetupError('Repository archive exceeds 300 MB cap')
                dst.write(block)
        temp.replace(archive)
    out.mkdir(parents=True,exist_ok=True)
    total=0
    with tarfile.open(archive) as tf:
        for item in tf:
            if not item.isfile():continue # never extract links, devices or permissions
            parts=Path(item.name).parts[1:]
            if not parts:continue
            total+=item.size
            if total>1024**3:raise SetupError('Extracted repository exceeds 1 GB cap')
            dest=safe_relative(out,Path(*parts));dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(tf.extractfile(item).read())
    write_json(marker,{'url':url,'archive_sha256':file_hash(archive),'base_commit':row['base_commit']})

def snapshot_hashes(workflow,rows):
    paths=[ROOT/'data/exclusions.json']
    if workflow=='analytics':
        from .analytics import db_path
        paths += [ROOT/'data/bird_tasks.json']+list({db_path(r) for r in rows})
    elif workflow=='support':paths += list((ROOT/'vendor/tau2/data/tau2/domains/retail').glob('*'))
    else:
        from .engineering import repo_dir
        paths += [ROOT/'data/swe_tasks.json']
        for row in rows:paths+=list(repo_dir(row).rglob('*'))
    return {str(p.relative_to(ROOT)):file_hash(p) for p in sorted(paths) if p.is_file()}

def preflight(workflow,rows,cfg):
    report=[]
    if workflow=='analytics':
        from .analytics import db_path,query
        for row in rows:
            if not db_path(row).exists():raise SetupError('Missing bundled SQLite database: '+row['db_id'])
            result=query(db_path(row),row['SQL'],cfg['limits'])
            report.append({'task_id':task_id(workflow,row),'reference_ok':result['ok'],'error':result.get('error')})
            if not result['ok']:raise SetupError(f"Reference SQL cannot be evaluated for task {row['question_id']}: {result.get('error')}")
    elif workflow=='support':
        from .support import check_reference
        for row in rows:report.append({'task_id':task_id(workflow,row),'reference_db_hash':check_reference(row)})
    else:
        import shutil,subprocess,importlib.util
        if not shutil.which('docker'):raise SetupError('Docker is required for engineering; see README')
        if subprocess.run(['docker','info'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
            raise SetupError('Start Docker Desktop / Docker Engine before preparing engineering')
        if importlib.util.find_spec('swebench') is None:raise SetupError('Install requirements-engineering.txt first')
        for row in rows:
            download_repo(row)
            image=row['image']
            if not image.startswith('swebench/'):
                raise SetupError('Unexpected Docker registry in benchmark task')
            inspected=subprocess.run(['docker','image','inspect',image],capture_output=True,text=True)
            if inspected.returncode:
                print('Downloading independent test image:',image,flush=True)
                subprocess.run(['docker','pull','--platform','linux/amd64',image],check=True)
                inspected=subprocess.run(['docker','image','inspect',image],capture_output=True,text=True,check=True)
            info=json.loads(inspected.stdout)[0]
            digests=info.get('RepoDigests',[])
            if not digests:raise SetupError('Docker image lacks a registry digest; cannot freeze evaluator')
            from .engineering import evaluate_episode
            check_dir=ROOT/'data/evaluator_preflight'/digest([row['instance_id'],digests[0],row['patch']])[:24]
            check_dir.mkdir(parents=True,exist_ok=True)
            print('Checking reference patch in independent tests:',row['instance_id'],flush=True)
            gold=evaluate_episode(row,{'artifact':row['patch']},check_dir,image_digest=digests[0])
            if not gold['correct']:
                raise SetupError('Reference patch fails independent tests: '+row['instance_id']+'. No model charge made.')
            report.append({'task_id':task_id(workflow,row),'repository_downloaded':True,
                           'docker_tests':'reference_patch_passed','reference_evaluator':gold['evaluator'],
                           'image_digest':digests[0],'image_id':info['Id'],
                           'architecture':info.get('Architecture')})
    return report
