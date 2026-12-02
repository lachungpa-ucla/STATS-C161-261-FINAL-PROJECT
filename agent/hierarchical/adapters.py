"""Small action adapters for the official public starter interface.

Only seat-visible state and the current legal template are used. No MCP calls.
The public SDK submits the returned LegalAction or structured action dict.
See official platform /skill/pokemon and /skill/werewolf.
"""
from dataclasses import dataclass
from itertools import product
from typing import Callable


class InvalidChoice(ValueError):
    """The candidate is outside the current legal action/template."""


@dataclass(frozen=True)
class Choice:
    kind: str
    prompt: dict
    schema: dict
    build: Callable
    fallback: Callable


def obj(properties):
    return {'type':'object','properties':properties,'required':list(properties),'additionalProperties':False}


def field(value,name,default=None):
    return value.get(name,default) if isinstance(value,dict) else getattr(value,name,default)


def discrete_choice(legal):
    actions={field(a,'action_id'):a for a in legal}
    if not actions or None in actions or not all(isinstance(a,str) for a in actions):
        raise InvalidChoice('No valid discrete action IDs')
    schema=obj({'action_id':{'type':'string','enum':list(actions)}})
    prompt={'legal_actions':[{'action_id':a,'label':field(v,'label','')} for a,v in actions.items()]}
    def build(answer):
        aid=answer.get('action_id') if isinstance(answer,dict) else None
        if not isinstance(aid,str) or aid not in actions: raise InvalidChoice('Unknown action ID')
        return actions[aid]
    return Choice('choose_action',prompt,schema,build,lambda:next(iter(actions.values())))


def lineup_choice(template):
    roster=template.get('roster')
    if not isinstance(roster,list) or len(roster)<4 or not all(isinstance(x,str) for x in roster) or len(set(roster))!=len(roster):
        raise InvalidChoice('Missing or invalid roster')
    species={'type':'string','enum':roster}
    schema=obj({'bring':{'type':'array','items':species},'leads':{'type':'array','items':species}})
    def build(answer):
        if not isinstance(answer,dict): raise InvalidChoice('Expected lineup object')
        bring,leads=answer.get('bring'),answer.get('leads')
        for value,n in ((bring,4),(leads,2)):
            if not isinstance(value,list) or len(value)!=n or not all(isinstance(x,str) and x in roster for x in value) or len(set(value))!=n:
                raise InvalidChoice('Lineup must use distinct drafted species')
        if not set(leads)<=set(bring): raise InvalidChoice('Leads must be part of bring')
        return {'type':'select_lineup','bring':list(bring),'leads':list(leads)}
    return Choice('select_lineup',{'roster':list(roster)},schema,build,lambda:build({'bring':roster[:4],'leads':roster[:2]}))


def doubles_choice(template):
    slots=template.get('slots')
    if not isinstance(slots,list) or len(slots)!=2 or any(not isinstance(s,dict) for s in slots): raise InvalidChoice('Expected two slots')
    # Server position indexes are authoritative, even if list order changes.
    by_index={s.get('slot'):s for s in slots}
    if set(by_index)!={0,1}: raise InvalidChoice('Expected slots 0 and 1')
    normalized=[]; expanded=[]; properties={}
    for i in (0,1):
        slot=by_index[i]; options=slot.get('options')
        if not isinstance(options,list) or not options: raise InvalidChoice('Empty slot options')
        normalized_options=[]; legal_answers=[]
        for j,opt in enumerate(options):
            if not isinstance(opt,dict): raise InvalidChoice('Malformed slot option')
            kind=opt.get('type'); opt=dict(opt)
            if kind=='move':
                if not isinstance(opt.get('move_id'),str): raise InvalidChoice('Missing move ID')
                targets=opt.get('targets') or [0]
                if not isinstance(targets,list) or not all(type(t) is int and t in (-2,-1,0,1,2) for t in targets): raise InvalidChoice('Invalid target list')
                opt['targets']=targets
                opt['target_meanings']={str(t):('OPPONENT A' if t==1 else 'OPPONENT B' if t==2 else 'SELF/FIELD/SPREAD' if t==0 else 'SELF' if t==-(i+1) else 'ALLY') for t in targets}
                legal_answers.extend({'option':j,'target':t} for t in targets)
            elif kind=='switch':
                if not isinstance(opt.get('species'),str): raise InvalidChoice('Missing switch species')
                legal_answers.append({'option':j,'target':None})
            elif kind=='pass': legal_answers.append({'option':j,'target':None})
            else: raise InvalidChoice('Unknown slot option type')
            normalized_options.append(opt)
        normalized.append({**slot,'options':normalized_options}); expanded.append(legal_answers)
        properties[f'slot_{i}']=obj({'option':{'type':'integer','enum':list(range(len(options)))},'target':{'type':['integer','null']}})
    def build(answer):
        if not isinstance(answer,dict): raise InvalidChoice('Expected joint action object')
        result={'type':'doubles_turn'}
        for i in (0,1):
            key=f'slot_{i}'; pick=answer.get(key)
            if not isinstance(pick,dict) or type(pick.get('option')) is not int or pick not in expanded[i]: raise InvalidChoice('Slot option or target not legal')
            opt=normalized[i]['options'][pick['option']]; kind=opt['type']
            if kind=='move': result[key]={'type':'move','move_id':opt['move_id'],'target':pick['target']}
            elif kind=='switch': result[key]={'type':'switch','species':opt['species']}
            else: result[key]={'type':'pass'}
        a,b=result['slot_0'],result['slot_1']
        if a['type']==b['type']=='pass': raise InvalidChoice('Both slots cannot pass')
        if a['type']==b['type']=='switch' and a['species']==b['species']: raise InvalidChoice('Duplicate switch destination')
        return result
    def fallback():
        for a,b in product(*expanded):
            try: return build({'slot_0':a,'slot_1':b})
            except InvalidChoice: continue
        raise InvalidChoice('No valid joint action in template')
    return Choice('doubles_turn',{'slots':normalized,'notice':template.get('notice'),'target_legend':template.get('target_legend')},obj(properties),build,fallback)


def action_choice(state):
    legal=list(state.legal_actions)
    if not legal: raise InvalidChoice('No current legal action; runtime must wait')
    if len(legal)==1:
        raw=field(legal[0],'input',{})
        template=raw.get('action') if isinstance(raw,dict) else None
        if isinstance(template,dict):
            kind=template.get('type')
            if kind=='select_lineup': return lineup_choice(template)
            if kind=='doubles_turn': return doubles_choice(template)
        if field(legal[0],'action_id') in ('select_lineup','doubles_turn'):
            raise InvalidChoice('Missing structured action template')
    return discrete_choice(legal)


def message_choice(raw,requests_left,send,end,*,word_limit=50,char_limit=500):
    """Factory supplied by entry.py so this adapter is independently testable."""
    players=raw.get('players') or []; gs=raw.get('game_state') or {}
    own=raw.get('your_position'); alive=gs.get('alive') if isinstance(gs,dict) else None
    alive_names=set(alive) if isinstance(alive,list) and all(isinstance(n,str) for n in alive) else None
    seats=sorted({p['position'] for p in players if isinstance(p,dict) and type(p.get('position')) is int and p['position']!=own and (alive_names is None or p.get('name') in alive_names)})
    def message_key(msg,recipients):
        return (' '.join(msg.lower().split()),tuple(recipients or []))
    prior=set()
    for m in raw.get('new_messages') or []:
        if isinstance(m,dict) and m.get('sender')==own and m.get('type')=='chat' and isinstance(m.get('content'),str):
            rec=m.get('recipients')
            if rec is None or isinstance(rec,list) and all(type(i) is int for i in rec): prior.add(message_key(m['content'],rec))
    schema=obj({'decision':{'type':'string','enum':['send','end']},'message':{'type':'string'},'recipient':{'type':['integer','null'],'enum':[None,*seats]}})
    def build(answer):
        if not isinstance(answer,dict): raise InvalidChoice('Expected message object')
        if answer.get('decision')=='end': return end
        if answer.get('decision')!='send' or requests_left<=0: raise InvalidChoice('No chat allowed')
        msg=answer.get('message'); recipient=answer.get('recipient')
        if not isinstance(msg,str) or not msg.strip() or len(msg.split())>word_limit or len(msg)>char_limit: raise InvalidChoice('Invalid message length')
        if recipient is not None and (type(recipient) is not int or recipient not in seats): raise InvalidChoice('Invalid private recipient')
        recipients=None if recipient is None else [recipient]
        if message_key(msg,recipients) in prior: raise InvalidChoice('Repeated own message in same window')
        return send(msg.strip(),recipients)
    prompt={'message_requests_left':requests_left,'word_limit':word_limit,'character_limit':char_limit,'living_private_recipients':seats,'recipient_null_means_broadcast':True,'instructions':'Send one concise chat or end participation. A private chat has exactly one recipient.'}
    return Choice('message',prompt,schema,build,lambda:end)
