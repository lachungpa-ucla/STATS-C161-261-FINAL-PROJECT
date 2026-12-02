"""Optional local Gen 9 reference data (poke-env); never connects to Showdown.
No private game data is retrieved. Unknown IDs are omitted.
"""
from functools import lru_cache
from .tactics import norm

@lru_cache(maxsize=1)
def load_dex():
    try:
        from poke_env.data import GenData
        data=GenData.from_gen(9)
        return data.moves,data.pokedex
    except (ImportError,AttributeError,ValueError,OSError,TypeError):
        return {},{}

def move_reference(move_id,moves):
    m=moves.get(norm(move_id))
    if not isinstance(m,dict): return None
    # Static nominal fields only. Never equate these with in-battle values.
    fields=('type','category','basePower','accuracy','priority','target','multihit','recoil','drain','boosts','self','secondary','secondaries','desc','shortDesc')
    return {k:m[k] for k in fields if k in m}

def species_reference(species,dex):
    m=dex.get(norm(species))
    if not isinstance(m,dict): return None
    return {k:m[k] for k in ('types','baseStats','abilities') if k in m}

def reference_for_choice(choice,raw,moves=None,dex=None):
    if moves is None or dex is None: moves,dex=load_dex()
    out={'moves':{},'species':{}}
    for slot in choice.prompt.get('slots',[]):
        if not isinstance(slot,dict): continue
        for o in slot.get('options',[]):
            if not isinstance(o,dict): continue
            if o.get('type')=='move' and isinstance(o.get('move_id'),str):
                ref=move_reference(o['move_id'],moves)
                ref=ref or {}
                for src,dst in (('move_type','type'),('category','category'),('base_power','basePower'),('priority','priority')):
                    if src in o: ref[dst]=o[src]
                a=o.get('accuracy')
                if type(a) in (int,float) and 0<=a<=100: ref['accuracy']=a*100 if a<=1 else a
                if a is True: ref['accuracy']=100
                if ref: out['moves'][o['move_id']]=ref
            if o.get('type')=='switch' and isinstance(o.get('species'),str):
                ref=species_reference(o['species'],dex)
                if ref: out['species'][o['species']]=ref
    roster=choice.prompt.get('roster',[])
    if isinstance(roster,list):
        for species in roster:
            if isinstance(species,str):
                ref=species_reference(species,dex)
                if ref: out['species'][species]=ref
    obs=raw.get('observation') if isinstance(raw,dict) else None
    if isinstance(obs,dict):
        # Server provides per-slot move metadata. Prefer this over the nominal local dex.
        for slot_moves in obs.get('available_moves') or []:
            if not isinstance(slot_moves,list): continue
            for move in slot_moves:
                if not isinstance(move,dict) or not isinstance(move.get('id'),str): continue
                name=move['id']; ref=dict(out['moves'].get(name,{}))
                for source,target in (('type','type'),('category','category'),('base_power','basePower'),('priority','priority'),('target','target')):
                    if source in move: ref[target]=move[source]
                a=move.get('accuracy')
                if type(a) in (int,float) and 0<=a<=100: ref['accuracy']=a*100 if a<=1 else a
                if a is True: ref['accuracy']=100
                out['moves'][name]=ref
        for group in ('your_roster','opponent_roster','active_pokemon','opponent_active_pokemon'):
            rows=obs.get(group) or []
            if not isinstance(rows,list): continue
            for row in rows:
                if not isinstance(row,dict) or not isinstance(row.get('species'),str): continue
                species=row['species']; ref=dict(out['species'].get(species,{}))
                if isinstance(row.get('types'),list): ref['types']=row['types']
                if isinstance(row.get('base_stats'),dict): ref['baseStats']=row['base_stats']
                if ref: out['species'][species]=ref
                for move in row.get('moves') or []:
                    if isinstance(move,str):
                        mr=move_reference(move,moves)
                        if mr: out['moves'].setdefault(move,mr)
        draft_cards=list(obs.get('available_cards') or [])
        rosters=obs.get('rosters')
        if isinstance(rosters,dict):
            for team in rosters.values():
                if isinstance(team,list): draft_cards.extend(team)
        for row in draft_cards:
            if not isinstance(row,dict) or not isinstance(row.get('species'),str): continue
            species=row['species']; ref=species_reference(species,dex)
            if ref: out['species'][species]=ref
            for move in row.get('moves') or []:
                if isinstance(move,str):
                    ref=move_reference(move,moves)
                    if ref: out['moves'][move]=ref
    # Server lineup template uses normalized species IDs; preserve observed roster metadata.
    for name in roster if isinstance(roster,list) else []:
        ref=next((v for k,v in out['species'].items() if norm(k)==norm(name) and k!=name),None)
        if ref: out['species'][name]={**out['species'].get(name,{}),**ref}
    if not out['moves'] and not out['species']: return {}
    out['note']='Server move/roster metadata takes precedence over optional local Gen 9 dex. Nominal base stats/power, NOT actual damage. Live state overrides reference.' 
    return out
