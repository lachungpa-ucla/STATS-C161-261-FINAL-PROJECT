"""Per-match evidence ledger. Store full observations; send bounded summaries."""
from collections import Counter
import json
import re

OMIT = {'legal_actions','next_actions','new_messages','session_id','runtime_adapter','legal_action_count'}
SECRET = re.compile(r'(?:api[_-]?key|official[_-]?agent[_-]?key|authorization|password|credential|access[_-]?token|claim[_-]?token|secret)', re.I)

def clean(value):
    if isinstance(value, dict):
        return {str(k):clean(v) for k,v in value.items() if not SECRET.search(str(k))}
    if isinstance(value, (list,tuple)): return [clean(v) for v in value]
    if isinstance(value,str):
        # Redact recognizable credential values even inside text fields.
        return re.sub(r'eak_live_[0-9a-fA-F]{64}|sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{24,}|eyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}', '[REDACTED]', value)
    if isinstance(value, (int,float,bool)) or value is None: return value
    return str(value)

def dumps(x):
    return json.dumps(x, ensure_ascii=False, separators=(',', ':'), default=str)

def compact(x, budget):
    """Bound context by JSON size; never produce malformed/truncated JSON."""
    if len(dumps(x)) <= budget: return x
    if isinstance(x, str): return x[:max(0,budget//2)] + ' [shortened]'
    if isinstance(x, list):
        out=[]
        for item in reversed(x):
            item=compact(item,max(200,budget//3))
            if len(dumps([item]+out))>budget-60: break
            out.insert(0,item)
        return {'recent':out,'omitted_count':len(x)-len(out)}
    if isinstance(x,dict):
        out={}; omitted=[]
        priority={'observation':0,'game_state':1,'players':2,'your_position':3,'phase':4}
        keys=sorted(x,key=lambda k:priority.get(k,5))
        for k in keys:
            left=budget-len(dumps(out))-100
            if left<250: omitted.append(k); continue
            v=compact(x[k], min(left, max(250,budget//2)))
            if len(dumps({**out,k:v}))<=budget-100: out[k]=v
            else: omitted.append(k)
        if omitted: out['_omitted_fields']=omitted[:30]
        return out
    return x

class Memory:
    def __init__(self):
        self.events=[]; self.messages=[]; self.seen=set(); self.snapshots=[]
        self.last_snapshot=None; self.action_log=[]; self.analysis={}; self.analysis_revision=-1
    def observe(self,state):
        raw=clean({k:v for k,v in state.raw.items() if k not in OMIT})
        messages=getattr(state,'new_messages',None) or state.raw.get('new_messages') or []
        for msg in messages:
            field=msg.get if isinstance(msg,dict) else lambda k,d=None: getattr(msg,k,d)
            key=field('seq',None)
            if key is None: key=field('index',None)
            if key is None: key=field('message_id',None)
            if key is None or key in self.seen: continue
            self.seen.add(key)
            if field('type','chat')!='chat': continue
            event=clean({'id':f'm{key}','sender':field('sender'),'recipients':list(field('recipients') or []),'text':field('content',''),'move_index':field('move_index'),'observed_day':(raw.get('game_state') or {}).get('day') if getattr(state,'phase',None)=='messaging' and isinstance(raw.get('game_state'),dict) else None})
            self.messages.append(event); self.events.append(event)
        # Exclude ticking clocks from revision comparison, but keep them in current view.
        signature=dumps({k:v for k,v in raw.items() if k not in {'messaging_seconds_left','server_time','time_remaining'}})
        if signature!=self.last_snapshot:
            self.last_snapshot=signature
            event={'id':f's{len(self.snapshots)}','version':getattr(state,'state_version',None),'state':raw}
            self.snapshots.append(event); self.events.append(event)
        return raw
    def record(self,choice,answer,source):
        self.action_log.append({'id':f'a{len(self.action_log)}','decision':choice,'answer':clean(answer),'source':source})
    def context(self):
        snapshots=[{'id':s['id'],'version':s['version'],'state':compact(s['state'],1700)} for s in self.snapshots[-6:]]
        # Keep per-speaker history even after the global recent transcript rolls over.
        by_sender={}
        for event in self.messages:
            by_sender.setdefault(str(event['sender']),[]).append(event)
        per_sender={k:{'count':len(v),'first':compact(v[0],350),'latest':compact(v[-1],350)} for k,v in by_sender.items()}
        # Preserve authoritative vote history and eliminated roles separately from generic snapshot truncation.
        gs=self.snapshots[-1]['state'].get('game_state',{}) if self.snapshots else {}
        ledger={k:compact(gs[k],3500) for k in ('dead','vote_history','alive') if isinstance(gs,dict) and k in gs}
        return {'public_game_ledger':ledger,'speaker_profiles':compact(per_sender,4500),'recent_states':compact(snapshots,6500),'recent_messages':compact(self.messages[-45:],6500),
                'messages_by_sender':dict(Counter(m['sender'] for m in self.messages)),
                'prior_own_decisions':compact(self.action_log[-16:],2500),
                'history_counts':{'snapshots':len(self.snapshots),'messages':len(self.messages),'actions':len(self.action_log)}}
    @property
    def revision(self): return len(self.events)
