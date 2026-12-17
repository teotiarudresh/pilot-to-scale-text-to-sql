from __future__ import annotations
import hashlib, json, os, tempfile, time, re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICIES = {'p0': 0, 'p1': 0, 'p2': 1, 'p3': 3}
WORKFLOWS = ('support', 'engineering', 'analytics')

class SetupError(RuntimeError): pass
class BudgetStop(RuntimeError): pass
class ProviderError(RuntimeError): pass

def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))

def write_json(path, obj):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent, delete=False) as f:
        f.write(content); f.flush(); os.fsync(f.fileno()); temp = f.name
    os.replace(temp, path)

def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

def file_hash(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''): h.update(block)
    return h.hexdigest()

def json_object(text):
    text = (text or '').strip()
    candidates=[text]+list(reversed(re.findall(r'```(?:json)?\s*\n(.*?)```',text,re.DOTALL)))
    for candidate in candidates:
        try:
            x=json.loads(candidate,strict=False)
            if isinstance(x,dict):return x
        except (ValueError,TypeError):pass
    return {}

def now(): return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())

def source_hashes():
    files = [ROOT/'experiment.py', ROOT/'main_study.py', ROOT/'confirm_study.py'] + list((ROOT/'runner').glob('*.py')) + list((ROOT/'study').glob('*.py'))
    files += list((ROOT/'vendor/tau2/src').rglob('*.py'))
    return {str(p.relative_to(ROOT)): file_hash(p) for p in sorted(files)}

def safe_relative(root, name):
    p = (Path(root)/name).resolve()
    if not p.is_relative_to(Path(root).resolve()): raise SetupError('Path escapes its dataset directory')
    return p
