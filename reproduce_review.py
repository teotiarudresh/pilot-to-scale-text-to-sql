"""Validate the saved SQL inspection review; standard library only, no API calls."""
import json,hashlib
from pathlib import Path
from collections import Counter
P=Path(__file__).resolve().parent/'evidence/sql_review'
r=json.loads((P/'submitted_decisions.json').read_text())
assert hashlib.sha256((P/'cases.json').read_bytes()).hexdigest()==r['cases_sha256']
cases=json.loads((P/'cases.json').read_text())
m=json.loads((P/'sampling_and_label_mapping.json').read_text())
lookup={v['review_id']:v for v in m['mapping']}
assert len(r['reviews'])==30 and len({v['review_id'] for v in r['reviews']})==30
assert set(lookup)=={v['review_id'] for v in cases}=={v['review_id'] for v in r['reviews']}
cross=Counter((lookup[v['review_id']]['automated_correct'],v['reviewer_correct']) for v in r['reviews'])
assert cross=={(True,True):19,(False,True):7,(False,False):4}
clar=json.loads((P/'clarifications.json').read_text())
assert clar['C10']['original_reviewer_correct'] is True
assert clar['C12']['recommended_analysis_label'] is None
print(json.dumps({'review_count':30,'raw_correct':26,'raw_incorrect':4,'qualified_review':{'positive':26,'other_negative':3,'indeterminate':1},'automated_gate_changed':False,'review_method':'SQL inspection only; subsequent local execution checks are separate'},indent=2))
