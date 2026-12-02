"""Adapted from teammate pokemon_agent.py: matchup enrichment and lineup advice.
No independent policy, SDK dependency, or extra LLM request. Scores are ordinal.
"""
from .tactics import effectiveness, norm

SPREAD_FOES = set('rockslide heatwave blizzard dazzlinggleam muddywater hypervoice snarl icywind electroweb bleakwindstorm wildboltstorm sandsearstorm astralbarrage originpulse precipiceblades makeitrain'.split())
SPREAD_ALL = set('earthquake surf discharge bulldoze sludgewave explosion selfdestruct petalblizzard'.split())
LEAD_SUPPORT = set('fakeout tailwind icywind electroweb trickroom followme ragepowder'.split())

def rows(obs,key):
    data=obs.get(key,[])
    return data if isinstance(data,list) else []

def board(rows,i):
    return rows[i] if i<len(rows) and isinstance(rows[i],dict) else {}

def find(table,name):
    return next((v for k,v in table.items() if norm(k)==norm(name)),{})

def summary(p):
    if not isinstance(p,dict): return None
    keys=('species','types','current_hp','max_hp','current_hp_fraction','status','ability','item','boosts','fainted','moves')
    out={k:p[k] for k in keys if k in p and p[k] is not None}
    s=p.get('base_stats')
    if isinstance(s,dict) and 'spe' in s: out['base_speed_not_actual_speed']=s['spe']
    return out

def move_details(opt,slot,own,foes,reference):
    move=opt.get('move_id'); ref=find(reference.get('moves',{}),move)
    move_type=ref.get('type'); power=ref.get('basePower'); category=str(ref.get('category','')).lower()
    attacker=board(own,slot); ally=board(own,1-slot)
    stab=(1.5 if str(move_type).lower() in [str(t).lower() for t in attacker.get('types') or []] else 1.) if attacker.get('types') and move_type else None
    out={'option':opt.get('option'),'move_id':move,'category':category,'type':move_type,'nominal_power':power,'nominal_stab':stab,'priority':ref.get('priority'),'accuracy_percent':ref.get('accuracy')}
    # Unknown power is not zero damage. Status and variable-power moves remain separate.
    if category=='status': return out
    targets=[]
    for i,p in enumerate(foes):
        if not isinstance(p,dict) or p.get('fainted'): continue
        m=effectiveness(move_type,p.get('types'))
        item={'target':i+1,'species':p.get('species'),'type_multiplier':m}
        if m is not None and stab is not None and type(power) in (int,float) and power>0:
            item['nominal_effective_power']=round(power*stab*m,1)
        targets.append(item)
    out['opponent_matchups']=targets
    target_kind=norm(ref.get('target','')); mid=norm(move)
    if target_kind=='alladjacent' or mid in SPREAD_ALL:
        out['spread']='may hit ally'; out['ally_type_multiplier']=effectiveness(move_type,ally.get('types'))
        out['ally_species']=ally.get('species')
    elif target_kind=='alladjacentfoes' or mid in SPREAD_FOES: out['spread']='opponents'
    return {k:v for k,v in out.items() if v is not None}

def context(choice,raw,reference):
    obs=raw.get('observation'); obs=obs if isinstance(obs,dict) else {}
    own=rows(obs,'active_pokemon'); foes=rows(obs,'opponent_active_pokemon')
    if choice.kind=='doubles_turn':
        options=[]
        for i,slot in enumerate(choice.prompt.get('slots',[])):
            for j,opt in enumerate(slot.get('options',[])):
                if opt.get('type')=='move': options.append({'slot':i,**move_details({**opt,'option':j},i,own,foes,reference)})
        return {'board':{'own':[summary(p) for p in own],'opponents':[summary(p) for p in foes],**{k:obs[k] for k in ('turn','weather','fields','side_conditions','opponent_side_conditions') if k in obs}},'move_matchups':options,'note':'Type/STAB effective power only, not damage; spread, abilities, variable power, accuracy, boosts and actual speed can alter outcomes.'}
    if choice.kind=='select_lineup':
        return {'own_roster':[summary(p) for p in rows(obs,'your_roster')], 'opponent_roster':[summary(p) for p in rows(obs,'opponent_roster')], 'note':'Prefer complementary physical/special offense, Fake Out/Intimidate/speed control leads and a bulky reserve where the actual sets support it.'}
    return {}

def rerank_lineup(ranked,raw,reference):
    obs=raw.get('observation'); obs=obs if isinstance(obs,dict) else {}
    own={norm(p['species']):p for p in rows(obs,'your_roster') if isinstance(p,dict) and isinstance(p.get('species'),str)}
    foes=[p for p in rows(obs,'opponent_roster') if isinstance(p,dict) and p.get('types')]
    for row in ranked:
        bring=row['answer']['bring']; leads=row['answer']['leads']; bonus=0.; types=[]
        for name in bring:
            p=own.get(norm(name),{}); moves=p.get('moves') or []
            for m in moves:
                if isinstance(m,str):
                    ref=find(reference.get('moves',{}),m)
                    if str(ref.get('category','')).lower() in ('physical','special') and ref.get('type'): types.append(ref['type'])
        if foes and types:
            bonus+=.18*sum(any((effectiveness(t,p['types']) or 0)>1 for t in types) for p in foes)
            row['flags'].append('nominal actual move-type coverage vs visible opponent roster')
        for name in leads:
            p=own.get(norm(name),{}); moves={norm(m) for m in (p.get('moves') or []) if isinstance(m,str)}
            if moves & LEAD_SUPPORT: bonus+=.18
            if norm(p.get('ability',''))=='intimidate': bonus+=.18
        if bonus: row['flags'].append('teammate lineup support/coverage proxy')
        row['score']=round(row['score']+bonus,4)
    return sorted(ranked,key=lambda r:r['score'],reverse=True)

def rerank_battle(ranked,details):
    """Use teammate spread/friendly-fire knowledge when live target categories are absent."""
    moves={(m['slot'],m['option']):m for m in details.get('move_matchups',[])}
    for row in ranked:
        a=row['answer']; bonus=0.
        for i in (0,1):
            pick=a[f'slot_{i}']; d=moves.get((i,pick['option']),{}); t=pick.get('target')
            if d.get('spread')=='may hit ally' and t==0:
                if d.get('ally_type_multiplier')==0: bonus+=.2
                else: bonus-=.45; row['flags'].append('teammate spread warning: ally damage possible; check Protect/ability')
            if d.get('spread') in ('opponents','may hit ally') and t==0:
                # Only a small adjustment: existing evaluator may already score spread.
                bonus+=.1*sum((x.get('type_multiplier') or 0)>1 for x in d.get('opponent_matchups',[]))
        row['score']=round(row['score']+bonus,4)
    return sorted(ranked,key=lambda r:r['score'],reverse=True)
