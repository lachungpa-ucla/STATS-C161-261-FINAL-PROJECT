"""Conservative, deterministic candidate annotations. No fabricated battle state.

Damage is an explicitly simplified ordinary-hit model, not Showdown. Missing
modifiers/unknown moves are not inferred. Scores are ordinal hints, not wins.
"""
from itertools import combinations, permutations, product
from math import floor, isfinite

# Attack type -> (super-effective, resisted, immune); generation 9 ordinary chart.
CHART={
'normal':('', 'rock steel','ghost'), 'fire':('grass ice bug steel','fire water rock dragon',''),
'water':('fire ground rock','water grass dragon',''), 'electric':('water flying','electric grass dragon','ground'),
'grass':('water ground rock','fire grass poison flying bug dragon steel',''), 'ice':('grass ground flying dragon','fire water ice steel',''),
'fighting':('normal ice rock dark steel','poison flying psychic bug fairy','ghost'), 'poison':('grass fairy','poison ground rock ghost','steel'),
'ground':('fire electric poison rock steel','grass bug','flying'), 'flying':('grass fighting bug','electric rock steel',''),
'psychic':('fighting poison','psychic steel','dark'), 'bug':('grass psychic dark','fire fighting poison flying ghost steel fairy',''),
'rock':('fire ice flying bug','fighting ground steel',''), 'ghost':('psychic ghost','dark','normal'),
'dragon':('dragon','steel','fairy'), 'dark':('psychic ghost','fighting dark fairy',''),
'steel':('ice rock fairy','fire water electric steel',''), 'fairy':('fighting dragon dark','fire poison steel','')}

def effectiveness(attack_type, defender_types):
    if not isinstance(attack_type,str) or not isinstance(defender_types,(list,tuple)) or not defender_types: return None
    if not all(isinstance(t,str) and t.lower() in CHART for t in defender_types): return None
    a=attack_type.lower()
    if a not in CHART: return None
    strong,weak,immune=(s.split() for s in CHART[a]); result=1.
    for t in defender_types:
        t=t.lower(); result*=0 if t in immune else 2 if t in strong else .5 if t in weak else 1
    return result

def ordinary_damage(level,power,attack,defense,stab,type_multiplier,accuracy=1.,modifier=1.):
    """Approximate single ordinary damage hit, with 16 equiprobable rolls.
    All stats/modifiers supplied by caller. No critical hits or multi-hit effects.
    Does not model Showdown's intermediate rounding. Returns zero on immunity.
    """
    vals=(level,power,attack,defense,stab,type_multiplier,accuracy,modifier)
    if any(type(v) not in (int,float) or not isfinite(v) for v in vals): raise ValueError('non-finite damage input')
    if min(level,power,attack,defense,stab,modifier)<=0 or type_multiplier<0 or not 0<=accuracy<=1: raise ValueError('invalid damage input')
    base=floor(floor((floor(2*level/5)+2)*power*attack/defense)/50)+2
    rolls=[0 if type_multiplier==0 else max(1,floor(base*r/100*stab*type_multiplier*modifier)) for r in range(85,101)]
    return {'rolls':rolls,'expected_damage':round(accuracy*sum(rolls)/16,3),'accuracy':accuracy,'model':'simplified ordinary hit; not exact Showdown'}

def ko_probability(damage,hp):
    if type(hp) not in (int,float) or not isfinite(hp) or hp<=0: raise ValueError('invalid HP')
    return damage['accuracy']*sum(r>=hp for r in damage['rolls'])/len(damage['rolls'])

PROTECT={'protect','detect','spikyshield','kingsshield','banefulbunker','silktrap','burningbulwark','obstruct'}
SUPPORT={'tailwind','trickroom','helpinghand','followme','ragepowder','wideguard','quickguard','fakeout','icywind','electroweb','thunderwave','willowisp','taunt','encore','spore','reflect','lightscreen','auroraveil'}
SELF_SETUP={'swordsdance','nastyplot','calmmind','dragondance','bulkup','quiverdance','shellsmash','irondefense','agility','bellydrum','substitute','recover','roost','moonlight','synthesis','rest'}
# Known ally-targeting / beneficial actions; never categorically reject friendly fire.
ALLY_SUPPORT={'helpinghand','heal pulse','healpulse','pollenpuff','coaching','decorate','instruct','afteryou','floralhealing','life dew','lifedew','howl'}

def norm(x): return ''.join(c for c in str(x).lower() if c.isalnum())

def pokemon_candidates(choice,raw=None,reference=None):
    """Enumerate and score legal doubles answers using known target semantics.
    The official adapter remains authoritative. No speculative HP/stat extraction.
    """
    if choice.kind!='doubles_turn': return []
    slots=choice.prompt.get('slots',[])
    if not isinstance(slots,list) or len(slots)!=2: return []
    expanded=[]
    for slot in slots:
        options=slot.get('options',[]) if isinstance(slot,dict) else []
        choices=[]
        for idx,opt in enumerate(options):
            if not isinstance(opt,dict): continue
            targets=opt.get('targets') or [None] if opt.get('type')=='move' else [None]
            for t in targets:
                if isinstance(t,dict): t=t.get('target')
                choices.append({'option':idx,'target':t})
        expanded.append(choices)
    reference=reference or {}
    obs=(raw or {}).get('observation') or {}
    if not isinstance(obs,dict): obs={}
    own=obs.get('active_pokemon'); foes=obs.get('opponent_active_pokemon')
    own=own if isinstance(own,list) else []; foes=foes if isinstance(foes,list) else []
    def board(rows,i):
        return rows[i] if 0<=i<len(rows) and isinstance(rows[i],dict) else {}
    out=[]
    for a,b in product(*expanded):
        answer={'slot_0':a,'slot_1':b}
        try: built=choice.build(answer)
        except (ValueError,TypeError,KeyError,IndexError): continue
        if not isinstance(built,dict): continue
        score=0.; flags=[]; attacks=[]; protection=0; support=0
        for i in (0,1):
            action=built.get(f'slot_{i}',{})
            if not isinstance(action,dict): continue
            kind=action.get('type'); target=action.get('target'); move=norm(action.get('move_id',''))
            if kind=='pass': flags.append('forced/pass'); continue
            if kind=='switch': score+=.15; flags.append('switch: matchup unknown'); continue
            if kind!='move': continue
            if move in PROTECT: protection+=1; score+=.3; flags.append('protect'); continue
            if move in SUPPORT or move in SELF_SETUP or move in ALLY_SUPPORT:
                support+=1; score+=.65; flags.append('known utility:'+move); continue
            all_refs=reference.get('moves',{}); ref=all_refs.get(action.get('move_id'),{}) or next((r for k,r in all_refs.items() if norm(k)==move),{})
            if str(ref.get('category','')).lower()=='status':
                score+=.55; flags.append('nominal status move'); continue
            if type(target) is int and target>0:
                score+=2; attacks.append(target); flags.append('opponent-target move')
                power=ref.get('basePower'); acc=ref.get('accuracy')
                # Direct type chart on actual seat-visible types, not guessed stats.
                attacker=board(own,i); defender=board(foes,target-1); move_type=ref.get('type')
                mult=effectiveness(move_type,defender.get('types'))
                if mult is not None:
                    score+= {0:-4.5,.25:-1.4,.5:-.75,1:0,2:1.0,4:1.7}.get(mult,0)
                    flags.append(f'visible type chart x{mult:g} (ability/move exceptions possible)')
                    if mult>0 and isinstance(move_type,str) and isinstance(attacker.get('types'),list) and move_type.lower() in [str(x).lower() for x in attacker['types']]:
                        score+=.35; flags.append('nominal STAB')
                hp=defender.get('current_hp_fraction')
                if type(hp) in (int,float) and 0<hp<=1 and mult!=0:
                    score+=.4*(1-hp); flags.append('visible target HP fraction')
                if acc is True: acc=100
                if type(power) in (int,float) and type(acc) in (int,float) and power>0 and 0<=acc<=100:
                    score+=min(.8,power*acc/100/160); flags.append('nominal power/accuracy only')
            elif type(target) is int and target<0: score-=2.5; flags.append('own-side target: verify benefit')
            else:
                # A zero target is not inherently offensive. Score only documented
                # spread target categories when move metadata identifies one.
                target_kind=norm(ref.get('target',''))
                if target_kind in ('alladjacentfoes','alladjacent') and str(ref.get('category','')).lower() in ('physical','special'):
                    multipliers=[effectiveness(ref.get('type'),p.get('types')) for p in foes if isinstance(p,dict) and not p.get('fainted')]
                    score+=1.5+sum({0:-1,.25:-.4,.5:-.2,1:.35,2:.7,4:1.0}.get(m,.1) for m in multipliers)
                    if target_kind=='alladjacent':
                        ally=board(own,1-i); ally_mult=effectiveness(ref.get('type'),ally.get('types'))
                        if ally and not ally.get('fainted') and ally_mult!=0: score-=1.3; flags.append('spread may hit ally')
                    flags.append('known spread attack; verify field effects')
                else: score+=.5; flags.append('unresolved spread/self effect')
        if protection==2: score-=.6; flags.append('double protect: low immediate pressure')
        if protection and attacks: score+=.3
        if len(attacks)==2 and attacks[0]==attacks[1]: score+=.15; flags.append('focus fire: check overkill')
        out.append({'answer':answer,'score':round(score,3),'flags':flags,'approach':'pressure' if attacks else 'utility/positioning'})
    return sorted(out,key=lambda x:x['score'],reverse=True)

def tactical_shortlist(candidates,limit=6):
    """Include multiple target/utility styles rather than six near duplicates."""
    selected=[]; seen=set()
    for c in candidates:
        key=tuple(c['answer']['bring']) if 'bring' in c['answer'] else tuple(c['flags'])
        if key not in seen:
            seen.add(key); selected.append(c)
        if len(selected)>=limit: return selected
    for c in candidates:
        if c not in selected: selected.append(c)
        if len(selected)>=limit: break
    return selected


def lineup_candidates(choice,reference):
    """Rank legal lineups using own nominal species data only.

    Defense diversity, base-stat proxy and flexible speed lead. No opposing
    matchup, move sets, abilities or current stats are assumed. If the roster
    is not mapped entirely to known species, return no score rather than guess.
    """
    if choice.kind!='select_lineup': return []
    roster=choice.prompt.get('roster',[]); refs=reference.get('species',{})
    if not isinstance(roster,list) or len(roster)<4 or len(roster)>6 or not all(isinstance(x,str) and x in refs for x in roster): return []
    for x in roster:
        r=refs[x]; types=r.get('types'); stats=r.get('baseStats')
        if not isinstance(types,list) or not types or any(not isinstance(t,str) or t.lower() not in CHART for t in types): return []
        if not isinstance(stats,dict) or any(type(stats.get(k)) not in (int,float) or stats[k]<=0 for k in ('hp','atk','def','spa','spd','spe')): return []
    def defense(team):
        penalties=0.; coverage=0.
        for t in CHART:
            effects=[effectiveness(t,refs[x]['types']) for x in team]
            penalties+=max(0,sum(e>1 for e in effects)-1)
            coverage+=min(1,sum(e<1 for e in effects))
        return coverage*.10-penalties*.22
    def strength(x):
        s=refs[x]['baseStats']; return (s['hp']+s['def']+s['spd']+max(s['atk'],s['spa'])+s['spe'])/500
    out=[]
    for team in combinations(roster,4):
        base=sum(strength(x) for x in team)+defense(team)
        for leads in combinations(team,2):
            # Keep both possible lead orders in the legal space; one canonical
            # order is enough for this symmetric proxy. Manager may choose either.
            answer={'bring':list(team),'leads':list(leads)}
            try: choice.build(answer)
            except (ValueError,TypeError,KeyError,IndexError): continue
            score=base+.5*defense(leads)+.25*sum(strength(x) for x in leads)
            out.append({'answer':answer,'score':round(score,4),'flags':['own-team nominal stat and defensive coverage proxy; no opponent matchup'], 'approach':'flexible defensive coverage'})
    return sorted(out,key=lambda x:x['score'],reverse=True)


def draft_candidates(choice,raw,reference):
    """Nominal draft hints from the current public fixed card pool.

    No assumption about unknown opponent cards or exact simulator outcomes.
    The legal action list remains authoritative (including Item Clause).
    """
    obs=raw.get('observation')
    if not isinstance(obs,dict) or obs.get('phase')!='draft': return []
    cards={c['card_id']:c for c in obs.get('available_cards',[]) if isinstance(c,dict) and isinstance(c.get('card_id'),str)}
    ids=choice.schema.get('properties',{}).get('action_id',{}).get('enum',[])
    refs=reference.get('species',{}); moves=reference.get('moves',{})
    def find_ref(name,table): return next((v for k,v in table.items() if norm(k)==norm(name)),{})
    roster=obs.get('rosters',{}); own=roster.get(obs.get('current_seat'),[]) if isinstance(roster,dict) else []
    own=own if isinstance(own,list) else []
    known_types=[find_ref(c.get('species',''),refs).get('types') for c in own if isinstance(c,dict)]
    out=[]
    for aid in ids:
        if not isinstance(aid,str) or not aid.startswith('draft_pick:'): continue
        card=cards.get(aid.split(':',1)[1]); answer={'action_id':aid}
        if card is None: continue
        try: choice.build(answer)
        except (ValueError,TypeError,KeyError,IndexError): continue
        types=find_ref(card.get('species',''),refs).get('types'); score=0.; flags=[]
        move_names=card.get('moves') or []
        if isinstance(move_names,list):
            move_ids={norm(m) for m in move_names if isinstance(m,str)}
            if move_ids & PROTECT: score+=.4; flags.append('protect option')
            if move_ids & SUPPORT: score+=.6; flags.append('support/speed control/disruption option')
            if move_ids & SELF_SETUP: score+=.3; flags.append('setup/recovery option')
            if norm(card.get('ability',''))=='intimidate': score+=.45; flags.append('Intimidate support (ability interactions apply)')
            categories={str(find_ref(m,moves).get('category','')).lower() for m in move_names if isinstance(m,str)}
            if categories & {'physical','special'}: score+=.4; flags.append('known nominal damaging moves')
        if isinstance(types,list) and types:
            for t in CHART:
                e=effectiveness(t,types); prev=[effectiveness(t,x) for x in known_types if x]
                if e is not None and e<1 and any(x is not None and x>1 for x in prev): score+=.15
                if e is not None and e>1 and any(x is not None and x>1 for x in prev): score-=.15
            flags.append('nominal defensive coverage proxy')
        if flags: out.append({'answer':answer,'score':round(score,3),'flags':flags,'approach':'draft synergy proxy'})
    return sorted(out,key=lambda x:x['score'],reverse=True)
