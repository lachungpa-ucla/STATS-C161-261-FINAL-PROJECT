"""Small exact computations, not an invented battle simulator."""
from itertools import combinations
from math import log2
import re

def wolf_marginals(seats, count, confirmed_wolves=(), confirmed_nonwolves=(), weights=None):
    """Uniform prior over feasible assignments, optionally with positive relative weights.
    weights are keyed by frozenset of wolf seats, not calibrated unless externally fitted.
    """
    seats=set(seats); w=set(confirmed_wolves); v=set(confirmed_nonwolves)
    if w & v or not (w|v)<=seats or not 0<=count<=len(seats): raise ValueError('inconsistent evidence')
    unknown=sorted(seats-w-v); k=count-len(w)
    if not 0<=k<=len(unknown): raise ValueError('inconsistent wolf count')
    masses={i:0.0 for i in seats}; total=0.0; n=0
    for group in combinations(unknown,k):
        h=frozenset(w|set(group)); weight=1.0 if weights is None else float(weights.get(h,0.0))
        if not 0<=weight<float('inf'): raise ValueError('invalid weight')
        n+=1; total+=weight
        for i in h: masses[i]+=weight
    if total<=0: raise ValueError('no positive mass')
    return {'assignments':n,'marginals':{str(i):round(masses[i]/total,6) for i in sorted(seats)}}

def entropy(p):
    return -p*log2(p)-(1-p)*log2(1-p) if 0<p<1 else 0.0


def private_role_evidence(observation, own, seats):
    """Parse only documented, server-generated Werewolf private observation lines.

    The public transcript and display names are never parsed as private evidence.
    Returns (wolves, nonwolves, full_wolf_count_or_None). A malformed line adds
    no evidence. Seat labels are not display names.
    """
    if not isinstance(observation,str) or own not in seats: return set(),set(),None
    lines=observation.splitlines()
    if not lines or lines[0].strip()!='=== Werewolf ===': return set(),set(),None
    private=[]
    for line in lines[1:]:
        line=line.strip()
        if line.startswith('Day ') or line.startswith('Living:') or line.startswith('Dead:'): break
        private.append(line)
    role_lines=[re.fullmatch(r'Your role: (WOLF|VILLAGER|SEER)',x,re.I) for x in private]
    roles=[x.group(1).lower() for x in role_lines if x]
    if len(roles)!=1: return set(),set(),None
    role=roles[0]; w={own} if role=='wolf' else set(); v={own} if role!='wolf' else set(); count=None
    if role=='wolf':
        allies=[x.removeprefix('Your fellow wolves: ').strip() for x in private if x.startswith('Your fellow wolves: ')]
        if len(allies)==1 and re.fullmatch(r'Player\d+(?:,\s*Player\d+)*',allies[0]):
            ids=[int(x) for x in re.findall(r'Player(\d+)',allies[0])]
            if len(set(ids))==len(ids) and own not in ids and set(ids)<=set(seats):
                w.update(ids); count=len(w)
    if role=='seer':
        checks=[x.removeprefix('Your investigations: ').strip() for x in private if x.startswith('Your investigations: ')]
        pattern=r'Player\d+ is (?:wolf|villager)'
        if len(checks)==1 and re.fullmatch(pattern+r'(?:,\s*'+pattern+r')*',checks[0],re.I):
            for seat, result in re.findall(r'Player(\d+) is (wolf|villager)',checks[0],re.I):
                i=int(seat)
                if i in seats and i!=own: (w if result.lower()=='wolf' else v).add(i)
    return w,v,count

def werewolf_features(raw,choice=None,previous=None):
    """Only use explicit server fields. Unknown schema -> omit, never infer from chat."""
    players=raw.get('players'); gs=raw.get('game_state'); obs=raw.get('observation')
    if not isinstance(players,list) or not isinstance(gs,dict): return {}
    positions={p['position']:p.get('name') for p in players if isinstance(p,dict) and type(p.get('position')) is int}
    if not 7<=len(positions)<=16: return {'note':'Unsupported player count for exact role prior.'}
    if len(set(positions.values()))!=len(positions) or None in positions.values(): return {}
    by_name={v:k for k,v in positions.items()}; wolves=set(); nonwolves=set()
    def mark(pos,role):
        if pos not in positions or not isinstance(role,str): return
        r=role.lower().strip()
        if r in ('wolf','werewolf'): wolves.add(pos)
        elif r in ('villager','seer'): nonwolves.add(pos)
    # Documented dead roles. Accept only an explicitly named role in a record.
    dead=gs.get('dead')
    if isinstance(dead,dict):
        for name,entry in dead.items():
            if isinstance(entry,dict): mark(by_name.get(name),entry.get('role'))
            elif isinstance(entry,str): mark(by_name.get(name),entry)
    elif isinstance(dead,list):
        for entry in dead:
            if isinstance(entry,dict): mark(by_name.get(entry.get('name',entry.get('player'))),entry.get('role'))
    if isinstance(obs,dict):
        mark(raw.get('your_position'),obs.get('your_role',obs.get('role')))
    private_w,private_v,private_count=private_role_evidence(obs,raw.get('your_position'),positions)
    wolves.update(private_w); nonwolves.update(private_v)
    # Class format is authoritative at 14; other sizes use documented Testing defaults.
    count=2 if len(positions)<=11 else 3 if len(positions)<=15 else 4
    # Keep the known class count; an ally list may omit dead wolves.
    if private_count is not None and private_count>count and len(positions)!=14: count=private_count
    for source in (raw,gs):
        for key in ('num_wolves','wolf_count','n_wolves'):
            if type(source.get(key)) is int: count=source[key]
    extra_w,extra_v=role_evidence(raw,choice)
    wolves.update(extra_w); nonwolves.update(extra_v)
    if previous and previous.get('seat_names')==positions:
        wolves.update(previous.get('confirmed_wolves',[])); nonwolves.update(previous.get('confirmed_nonwolves',[]))
    if count is None: return {'note':'No verified wolf count for this table; omit prior.'}
    try: prior=wolf_marginals(positions,count,wolves,nonwolves)
    except ValueError: return {'note':'Inconsistent recognized role evidence; use server observation directly.'}
    prior.update({'assumption':'uniform over configurations consistent with parsed hard evidence; ignores unparsed checks, messages and behavior; class 14-seat count 3, other documented table-size defaults unless explicit count or full private wolf list','confirmed_wolves':sorted(wolves),'confirmed_nonwolves':sorted(nonwolves),'seat_names':positions})
    alive=gs.get('alive')
    if isinstance(alive,list) and all(isinstance(n,str) and n in by_name for n in alive):
        living={by_name[n] for n in alive}
        # All published dead wolves are known; exact living count only if every seat is accounted for.
        if set(positions)-living <= (wolves|nonwolves):
            live_w=count-len(wolves-living)
            if 0<=live_w<=len(living):
                prior['living_counts']={'wolves':live_w,'village':len(living)-live_w,'parity_distance':len(living)-2*live_w}
    prior['binary_information_bits']={i:round(entropy(p),4) for i,p in prior['marginals'].items()}
    return prior


def role_evidence(raw,choice=None):
    """Derive extra hard evidence from documented phase and complete legal list.
    At night_wolf every living nonwolf is legal. Only use complete, resolvable
    action IDs, never message claims. Do not assume observation field names.
    """
    gs=raw.get('game_state'); players=raw.get('players')
    if not isinstance(gs,dict) or not isinstance(players,list): return (),()
    names={p.get('name'):p.get('position') for p in players if isinstance(p,dict) and isinstance(p.get('name'),str) and type(p.get('position')) is int}
    phase=gs.get('phase'); self_seat=raw.get('your_position')
    if choice is None or choice.kind=='message' or self_seat not in names.values(): return (),()
    if phase=='night_seer': return (), (self_seat,)
    if phase!='night_wolf': return (),()
    alive=gs.get('alive'); opts=choice.schema.get('properties',{}).get('action_id',{}).get('enum',[])
    if not isinstance(alive,list) or not alive or not all(isinstance(n,str) and n in names for n in alive): return (self_seat,),()
    try: targets={int(x) for x in opts if isinstance(x,(str,int)) and str(x).isdigit()}
    except (ValueError,TypeError): return (self_seat,),()
    living={names[n] for n in alive}
    if not targets or len(targets)!=len(opts) or not targets<=living or self_seat not in living or self_seat in targets: return (self_seat,),()
    return tuple(sorted(living-targets)),tuple(sorted(targets))


def werewolf_candidates(choice,features,raw):
    """Rank currently legal choices by exact hard-evidence metrics only.
    Night targets lack a reliable numeric value model; leave to LLM.
    """
    if choice.kind=='message' or not features.get('marginals'): return []
    gs=raw.get('game_state',{}); phase=gs.get('phase'); own=str(raw.get('your_position'))
    if phase not in ('day_vote','night_seer'): return []
    if phase=='day_vote' and features['marginals'].get(own)!=0: return []
    options=choice.schema.get('properties',{}).get('action_id',{}).get('enum',[]); out=[]
    labels=choice.prompt.get('legal_actions',[])
    abstain={a.get('action_id') for a in labels if isinstance(a,dict) and str(a.get('label','')).strip().lower()=='abstain'}
    for option in options:
        if option in abstain: continue
        p=features['marginals'].get(str(option))
        if p is None: continue # Includes abstain; do not interpret seat number as universal.
        answer={'action_id':option}
        try: choice.build(answer)
        except (ValueError,TypeError,KeyError,IndexError): continue
        score=entropy(p) if phase=='night_seer' else p
        out.append({'answer':answer,'score':round(score,6),'wolf_probability':p,'approach':'information gain' if phase=='night_seer' else 'hard-evidence wolf likelihood','flags':['uniform hard-evidence posterior, not behavioral probability']})
    return sorted(out,key=lambda x:x['score'],reverse=True)
