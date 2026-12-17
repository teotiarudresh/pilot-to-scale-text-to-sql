"""Reproduce paper counts and exact bounds from saved evidence; no API calls."""
import json,zipfile,hashlib,sys
from pathlib import Path
from math import comb,fsum
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/'source_snapshot'))
from study.confirmation import lower,upper
with zipfile.ZipFile(ROOT/'evidence/confirmation_export.zip') as z:
 hashes=json.loads(z.read('CHECKSUMS.json'))
 for name,h in hashes.items():
  assert hashlib.sha256(z.read(name)).hexdigest()==h, 'Checksum mismatch: '+name
 rows=[json.loads(x) for x in z.read('records.jsonl').splitlines()]
 m=json.loads(z.read('manifest.json'));sel=json.loads(z.read('selection.json'));amend=json.loads(z.read('confirmation_amendment.json'))
 def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
 for obj,key in [(m,'manifest_hash'),(sel,'selection_hash'),(amend,'amendment_hash')]:assert digest({k:v for k,v in obj.items() if k!=key})==obj[key]
 rr=[r for r in rows if r['split']=='confirmation'];assert len(rr)==120 and len({r['episode_id'] for r in rr})==120
 assert all(r['policy']=='p3' for r in rr)
 s=sum(r['accepted'] and r['correct'] for r in rr);e=sum(r['accepted'] and not r['correct'] for r in rr)
 sl=lower(s,120);eu=upper(e,120)
 calls=[json.loads(z.read(n)) for n in z.namelist() if n.startswith('calls/') and n.endswith('.json')]
 result={'verified_checksums':len(hashes),'confirmation':{'reference_matches':s,'reference_disagreements':e,'unresolved':120-s-e,'success_lower':sl,'error_upper':eu,'revised_automated_gate_passes':sl>=.8 and eu<=.2},'total_api_charged_or_reserved_usd':sum(c['charged_or_reserved_usd'] for c in calls)}
 first=json.loads((ROOT/'evidence/pilot_first_eight.json').read_text());second=json.loads((ROOT/'evidence/pilot_remaining_review.json').read_text())
 labels={r['task_id']:r['policy_correct'] for r in first['reviews']+second['reviews']};assert len(labels)==26
 result['pilot']={}
 for policy in ['p0','p1','p2','p3']:
  raw=dict(S=0,E=0,U=0);reviewed=raw.copy()
  for r in rows:
   if r['split']!='pilot' or r['policy']!=policy:continue
   for counts,correct in [(raw,r['correct']),(reviewed,labels.get(r['task_id'],{}).get(policy,r['correct']))]:counts['U' if not r['accepted'] else 'S' if correct else 'E']+=1
  result['pilot'][policy]={'original':raw,'targeted_review_sensitivity':reviewed}
 assert (s,e)==(71,49)
 print(json.dumps(result,indent=2))
