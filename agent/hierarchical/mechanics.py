"""Legality-aware combinatorics; not a prediction of combat outcome."""
from itertools import combinations, permutations, product

def pokemon_features(choice):
    if choice.kind=='select_lineup':
        roster=list(dict.fromkeys(choice.prompt.get('roster',[])))
        n=sum(1 for team in combinations(roster,4) for _ in permutations(team,2))
        return {'ordered_lead_pairs_across_four_member_sets':n,'note':'Reserve order not counted; compare actual roster and matchups.'}
    if choice.kind!='doubles_turn': return {}
    slots=choice.prompt.get('slots',[])
    if len(slots)!=2: return {}
    expanded=[]
    for slot in slots:
        choices=[]
        for idx,option in enumerate(slot.get('options',[])):
            targets=option.get('targets') or [None]
            if option.get('type')!='move': targets=[None]
            for t in targets:
                if isinstance(t,dict): t=t.get('target')
                choices.append({'option':idx,'target':t})
        expanded.append(choices)
    # Reuse authoritative local adapter to reject joint incompatibilities.
    valid_count=0; types={}
    for a,b in product(*expanded):
        try: move=choice.build({'slot_0':a,'slot_1':b})
        except (ValueError,TypeError,KeyError,IndexError): continue
        valid_count+=1
        kind=move['slot_0']['type']+'+'+move['slot_1']['type']
        types[kind]=types.get(kind,0)+1
    return {'validated_joint_options':valid_count,'action_type_counts':types,'note':'Counts only; no exact damage or rollout estimates.'}
