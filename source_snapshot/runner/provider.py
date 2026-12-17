"""Text-only REST adapter. Credentials remain in environment; never in run artifacts.

Conservative local budget reservations, not a provider-side billing guarantee.
Each episode/stage has a unique request counter. Restart reuses successful replies
but never reuses one repeat's reply for another independent repeat.
"""
import json, math, os, urllib.request, urllib.error, time
from .common import *

ENDPOINTS = {
    'openai': ('https://api.openai.com/v1/chat/completions', 'OPENAI_API_KEY'),
    'gemini': ('https://generativelanguage.googleapis.com/v1beta/openai/chat/completions','GEMINI_API_KEY')}

def validate_config(cfg):
    allowed={'schema_version','provider','models','budget','temperature','seed','repeats','limits',
             'protocol_reviewed','study_task_counts','selection','analytics_ordered_tasks'}
    if set(cfg)!=allowed:raise SetupError('Unknown or missing configuration fields. Never add an API key to this file.')
    if set(cfg['models'])!={'agent','verifier','simulator','judge'}:raise SetupError('Invalid model roles')
    if set(cfg['budget'])!={'max_usd','max_requests'}:raise SetupError('Invalid budget fields')
    if type(cfg['seed'])is not int or type(cfg['protocol_reviewed'])is not bool:raise SetupError('Invalid seed or protocol_reviewed flag')
    if not cfg['study_task_counts'] or any(s not in {'pilot','heldout'} or type(n)is not int or n<1 for s,n in cfg['study_task_counts'].items()):
        raise SetupError('Set positive pilot and heldout study task counts')
    if set(cfg['study_task_counts'])!={'pilot','heldout'}:raise SetupError('Both pilot and heldout counts are required')
    if any(type(v)is not bool for v in cfg['analytics_ordered_tasks'].values()):raise SetupError('SQL ordering rules must be booleans')
    if cfg.get('schema_version') != 1: raise SetupError('Unsupported config schema')
    if cfg['provider'] not in ENDPOINTS: raise SetupError('provider must be openai or gemini')
    for role in ('agent', 'verifier', 'simulator', 'judge'):
        m=cfg['models'][role]
        if set(m)!={'name','input_usd_per_million','output_usd_per_million'}:
            raise SetupError('Unexpected model fields. Credentials belong only in the hidden prompt or environment.')
        if not isinstance(m['name'],str) or not m['name'] or 'CHOOSE' in m['name']: raise SetupError(f'Set models.{role}.name')
        for k in ('input_usd_per_million','output_usd_per_million'):
            if not isinstance(m[k],(int,float)) or not math.isfinite(m[k]) or m[k] <= 0:
                raise SetupError(f'Enter a positive, conservative current price for models.{role}.{k}')
    b=cfg['budget']
    if not isinstance(b['max_usd'],(int,float)) or not math.isfinite(b['max_usd']) or b['max_usd'] <= 0:
        raise SetupError('Set budget.max_usd to a positive spending limit')
    for section, keys in [('budget', ['max_requests']),('limits',['max_output_tokens','max_input_bytes','support_turns','engineering_steps','sql_timeout_seconds','sql_max_steps','sql_max_rows','sql_max_result_bytes'])]:
        for k in keys:
            v=cfg[section][k]
            if type(v) is not int or v<1: raise SetupError(f'{section}.{k} must be a positive integer')
    if cfg['limits'].get('reasoning_effort','default') not in {'default','low','medium','high'}:raise SetupError('Invalid reasoning_effort')
    if type(cfg['repeats']) is not int or cfg['repeats'] not in (1,2,4): raise SetupError('Supported frozen designs use one, two or four repeats per task-policy')
    if cfg.get('temperature') is not None and not 0 <= cfg['temperature'] <= 2:
        raise SetupError('temperature must be null or between 0 and 2')
    from study.selection import Config
    s=cfg['selection']
    Config(min_success=s['min_success'],max_incorrect_accept=s['max_incorrect_accept'],
           max_operating_cost=s['max_operating_cost'],cost_cap=2*s['max_operating_cost'],
           delta=s['delta'],initial_n=s['initial_n'])
    if not s['pilot_budgets_usd'] or any(not isinstance(b,(int,float)) or not math.isfinite(b) or b<=0 for b in s['pilot_budgets_usd']):
        raise SetupError('Pilot replay budgets must be positive finite numbers')

def output_tokens(provider, usage):
    # OpenAI completion_tokens already includes reasoning; never add it twice.
    output=usage['completion_tokens']
    if provider=='gemini':
        total=usage.get('total_tokens')
        if type(total) is not int or total<usage['prompt_tokens']:
            raise ProviderError('Gemini total token usage missing/invalid; reservation retained')
        output=max(output,total-usage['prompt_tokens'])
    return output

class Client:
    def __init__(self, cfg, run_dir, transport=None):
        validate_config(cfg)
        self.cfg=cfg; self.run_dir=Path(run_dir); self.calls=self.run_dir/'calls'
        self.calls.mkdir(parents=True,exist_ok=True)
        self.transport=transport or self._send
        self.episode=''; self.counter=0
        self._entries={p.name:self._small(read_json(p)) for p in self.calls.glob('*.json')}
    @staticmethod
    def _small(entry):
        return {k:entry.get(k) for k in ('episode','role','status','charged_or_reserved_usd','finish_reason','elapsed_seconds')}
    def _record(self,path,entry):
        write_json(path,entry);self._entries[path.name]=self._small(entry)
    def start(self, episode): self.episode=episode; self.counter=0
    def ledger(self):
        return list(self._entries.values())
    def spent(self): return sum(x['charged_or_reserved_usd'] for x in self.ledger())
    def _send(self, body):
        url, env=ENDPOINTS[self.cfg['provider']]
        key=os.environ.get(env)
        if not key: raise SetupError(f'Set {env} in your terminal; do not put it in config.json')
        request=urllib.request.Request(url, data=json.dumps(body).encode(),
                  headers={'Authorization':f'Bearer {key}','Content-Type':'application/json'})
        try:
            with urllib.request.urlopen(request, timeout=600) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            raise ProviderError(f'API HTTP {e.code}. Check account access, model ID, quota and request settings. No automatic retry.') from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ProviderError('API connection failed or timed out. Charge is unknown; reservation retained.') from None
    def ask(self, role, system, user):
        self.counter+=1
        model=self.cfg['models'][role]
        messages=[{'role':'system','content':system},{'role':'user','content':user}]
        body={'model':model['name'],'messages':messages}
        token_field='max_completion_tokens' if self.cfg['provider']=='openai' else 'max_tokens'
        body[token_field]=self.cfg['limits']['max_output_tokens']
        if self.cfg.get('temperature') is not None: body['temperature']=self.cfg['temperature']
        if self.cfg['provider']=='gemini':body['response_format']={'type':'json_object'}
        effort=self.cfg['limits'].get('reasoning_effort','default')
        if effort!='default':body['reasoning_effort']=effort
        request_hash=digest(body)
        call_key=digest([self.episode,self.counter,role,request_hash])
        previous=sorted(self.calls.glob(call_key+'-*.json'))
        for p in previous:
            cached=read_json(p)
            if cached['status']=='ok': return cached['text']
        nbytes=len(json.dumps(messages,ensure_ascii=False).encode('utf-8'))
        if nbytes>self.cfg['limits']['max_input_bytes']:
            raise SetupError('Prompt exceeds frozen input-byte limit; revise limits in a NEW run, never truncate silently')
        # UTF-8 byte count plus framing allowance deliberately over-reserves text tokens.
        input_cap=nbytes+2048
        reserve=(input_cap*model['input_usd_per_million']+body[token_field]*model['output_usd_per_million'])/1e6
        ledger=self.ledger()
        if len(ledger)>=self.cfg['budget']['max_requests'] or self.spent()+reserve>self.cfg['budget']['max_usd']:
            raise BudgetStop('Budget reservation or request limit reached. Completed work is saved.')
        path=self.calls/f'{call_key}-{len(previous):04d}.json'
        entry={'episode':self.episode,'counter':self.counter,'role':role,'request_hash':request_hash,
               'request':body,'provider':self.cfg['provider'],'model_config':model,'status':'pending',
               'charged_or_reserved_usd':reserve,'reservation_usd':reserve,'started_utc':now()}
        self._record(path,entry); started=time.monotonic()
        try:
            response=self.transport(body)
            usage=response.get('usage') or {}
            if not all(type(usage.get(k)) is int and usage[k]>=0 for k in ['prompt_tokens','completion_tokens']):
                raise ProviderError('Missing token usage: cannot account for cost; reservation retained')
            accounted_output=output_tokens(self.cfg['provider'],usage)
            cost=(usage['prompt_tokens']*model['input_usd_per_million']+accounted_output*model['output_usd_per_million'])/1e6
            text=response['choices'][0]['message'].get('content') or ''
            if not isinstance(text,str): raise ProviderError('Unexpected response content type')
            entry.update(status='ok',text=text,usage=usage,accounted_output_tokens=accounted_output,response_id=response.get('id'),
              returned_model=response.get('model'),finish_reason=response['choices'][0].get('finish_reason'),
              charged_or_reserved_usd=cost,elapsed_seconds=time.monotonic()-started)
            if cost>reserve+1e-9:
                entry['status']='accounting_error'; self._record(path,entry)
                raise ProviderError('Reported cost exceeds local reservation; stopped for accounting review')
            self._record(path,entry);return text
        except BaseException as exc:
            if entry['status']=='pending':
                entry.update(status='interrupted' if isinstance(exc,KeyboardInterrupt) else 'api_error',error_type=type(exc).__name__,elapsed_seconds=time.monotonic()-started)
                self._record(path,entry)
            raise
    def costs(self, episode):
        items=[x for x in self.ledger() if x['episode']==episode]
        return {'operating_api_usd':sum(x['charged_or_reserved_usd'] for x in items if x['role'] in ('agent','verifier')),
                'evaluation_api_usd':sum(x['charged_or_reserved_usd'] for x in items),
                'requests':len(items),'truncated_calls':sum(x.get('finish_reason')=='length' for x in items),
                'recorded_api_latency_seconds':sum(x.get('elapsed_seconds') or 0 for x in items),
                'successful_usage_estimate_usd':sum(x['charged_or_reserved_usd'] for x in items if x['status']=='ok'),
                'unknown_charge_reservations_usd':sum(x['charged_or_reserved_usd'] for x in items if x['status']!='ok'),
                'uncertain_charges':sum(x['status']!='ok' for x in items)}
