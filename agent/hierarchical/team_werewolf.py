"""Teammate Werewolf tracker/analyzer concepts adapted to official seat-visible state.
Claims, votes and accusations are soft evidence, never verified roles or probabilities.
No cross-game memory or independent LLM calls. The Manager retains final authority.
"""
from collections import Counter, defaultdict
import re
from .statistics import private_role_evidence

CLAIM=re.compile(r"\bi(?:['’]m| am)\s+(?:(?:the|a)\s+)?(seer|villager|werewolf|wolf)\b",re.I)

def features(raw,memory,hard):
    gs=raw.get('game_state'); players=raw.get('players')
    if not isinstance(gs,dict) or not isinstance(players,list): return {}
    names={p['position']:p['name'] for p in players if isinstance(p,dict) and type(p.get('position')) is int and isinstance(p.get('name'),str)}
    if not names or len(set(names.values()))!=len(names): return {}
    seat_by_name={v:k for k,v in names.items()}; own=raw.get('your_position')
    if own not in names: return {}
    alive=gs.get('alive'); living={seat_by_name[n] for n in alive if isinstance(n,str) and n in seat_by_name} if isinstance(alive,list) else set(names)
    votes={}; eliminated={}
    for rec in gs.get('vote_history') or []:
        if not isinstance(rec,dict) or type(rec.get('day')) is not int or not isinstance(rec.get('votes'),dict): continue
        day=rec['day']; votes[day]={seat_by_name[a]:seat_by_name[b] for a,b in rec['votes'].items() if a in seat_by_name and isinstance(b,str) and b in seat_by_name and b!='abstain'}
        if rec.get('eliminated') in seat_by_name: eliminated[day]=seat_by_name[rec['eliminated']]
    deaths={}
    for rec in gs.get('dead') or []:
        if isinstance(rec,dict) and rec.get('player') in seat_by_name and rec.get('role') in ('wolf','werewolf','villager','seer'):
            deaths[seat_by_name[rec['player']]]=rec
    claims=defaultdict(set); accusations=defaultdict(set); defenses=defaultdict(set); counts=Counter(); evidence=defaultdict(set)
    # Only public chats count as public claims. Private chats stay in existing history.
    # Use exact PlayerN boundaries; never derive a seat from a display name.
    for m in memory.messages:
        sender=m.get('sender'); text=m.get('text'); eid=m.get('id')
        if type(sender) is not int or sender not in names or not isinstance(text,str) or m.get('recipients'): continue
        counts[sender]+=1
        for match in CLAIM.finditer(text):
            role=match.group(1).lower(); claims[sender].add('wolf' if role=='werewolf' else role); evidence[sender].add(eid)
        # Explicit reference patterns only; not a semantic entailment engine.
        for n in names:
            if n==sender: continue
            token=rf'\bPlayer{n}\b'
            if re.search(rf'\b(?:suspect|accuse|vote for|vote out)\s+{token}|{token}\s+(?:is|seems)\s+(?:suspicious|sus|a wolf|a werewolf|lying)\b',text,re.I):
                accusations[sender].add((m.get('observed_day'),n)); evidence[sender].add(eid)
            if re.search(rf'\b(?:trust|believe|defend)\s+{token}|{token}\s+is\s+(?:innocent|not a wolf)\b',text,re.I):
                defenses[sender].add((m.get('observed_day'),n)); evidence[sender].add(eid)
    seer_claims={i for i in living if 'seer' in claims[i]}; profiles={}
    for i in sorted(living):
        flags=[]; role_claims=sorted(claims[i]); score=0.
        if len(role_claims)>1: flags.append('multiple explicit role claims (check context)'); score+=.2
        if len(seer_claims)>1 and i in seer_claims: flags.append('contested Seer claim; not proof'); score+=.08
        mismatch=0; reverse=0; innocent=0; wolf_votes=0; plurality=0; n_votes=0
        for d,vs in votes.items():
            if i not in vs: continue
            target=vs[i]; n_votes+=1
            if d in eliminated and target==eliminated[d]: plurality+=1
            if d in eliminated and target==eliminated[d] and target in deaths:
                if deaths[target]['role'] in ('villager','seer'): innocent+=1
                elif deaths[target]['role'] in ('wolf','werewolf'): wolf_votes+=1
            # Compare only explicit claims observed during a known discussion day.
            suspects={x for day,x in accusations[i] if day==d}
            if suspects and target not in suspects: mismatch+=1
            if (d,target) in defenses[i]: reverse+=1
        if mismatch: flags.append(f'{mismatch} accusation/vote changes (may be rational)'); score+=min(.2,.08*mismatch)
        if reverse: flags.append(f'{reverse} defense/vote reversals (check context)'); score+=min(.18,.09*reverse)
        if innocent: flags.append(f'{innocent} votes on eliminated nonwolves'); score+=min(.15,.05*innocent)
        if wolf_votes: flags.append(f'{wolf_votes} votes on eliminated wolves; may include bussing'); score-=min(.12,.04*wolf_votes)
        profiles[str(i)]={'name':names[i],'claims':role_claims,'flags':flags,'heuristic_suspicion':round(max(0.,min(.5,score)),3),'public_message_count':counts[i],'plurality_vote_fraction':round(plurality/n_votes,3) if n_votes else None,'votes_observed':n_votes,'evidence_ids':sorted(e for e in evidence[i] if isinstance(e,str))[-8:],'recent_accusations':sorted({n for day,n in accusations[i] if day==gs.get('day')}),'recent_defenses':sorted({n for day,n in defenses[i] if day==gs.get('day')})}
    obs=raw.get('observation'); role=None
    if isinstance(obs,str) and obs.startswith('=== Werewolf ==='):
        m=re.match(r'=== Werewolf ===\s*\nYour role: (WOLF|VILLAGER|SEER)\b',obs,re.I)
        if m: role=m.group(1).lower()
    elif isinstance(obs,dict): role=obs.get('your_role',obs.get('role')); role=role.lower() if isinstance(role,str) else None
    if role=='werewolf': role='wolf'
    pw,pv,_=private_role_evidence(obs,own,names)
    # The teammate's reveal policy is advisory: counterclaims/verified wolf findings
    # often warrant disclosure, but never force a reveal or reveal private notes.
    policy=None
    if role=='seer':
        checked_wolves=sorted((pw|set(hard.get('confirmed_wolves',[])))&living-{own})
        rival=sorted(seer_claims-{own}); checked=(pw|pv)-{own}
        prior_reveal='seer' in claims[own]
        if checked_wolves: policy='Strongly consider truthful public reveal of checks and coordinate a vote on a living verified wolf.'
        elif rival and checked: policy='Consider truthful counterclaim with verified checks; a rival claim is not automatically a wolf.'
        elif prior_reveal and checked: policy='If already publicly revealed, consider sharing new verified results.'
        elif len(living)<=6 and checked: policy='Late game: compare value of revealing verified checks against risk of elimination.'
        else: policy='Avoid gratuitous disclosure; preserve checks unless faction utility favors revealing.'
    return {'role':role,'profiles':profiles,'seer_reveal_guidance':policy,'own_public_claims':sorted(claims[own]),'living_seer_claimants':sorted(seer_claims),'note':'Teammate heuristic flags, not probabilities. Regex patterns can miss context or quoted/negated claims; plurality agreement alone is not wolf evidence. Observed-day associations may be incomplete. No Doctor exists.'}

def rank(choice,raw,hard,soft,base):
    """Mix only ordinal advisory scores; verified zero/one remains dominant."""
    if not soft or choice.kind=='message': return base
    phase=(raw.get('game_state') or {}).get('phase'); role=soft.get('role'); profiles=soft.get('profiles',{})
    if phase in ('day_vote','night_seer') and base:
        for row in base:
            p=row.get('wolf_probability'); aid=row['answer']['action_id']; prof=profiles.get(aid,{})
            if p is None: continue
            if 0<p<1:
                # Tiny tie-break, not a posterior update. Never override hard evidence.
                row['score']=round(row['score']+.08*prof.get('heuristic_suspicion',0.),6)
                if prof.get('flags'): row['flags'].append('soft behavior tie-break, not calibrated')
        return sorted(base,key=lambda r:r['score'],reverse=True)
    if phase not in ('night_wolf','day_vote') or (phase=='day_vote' and role!='wolf'): return base
    # Rank wolf night targets using claimed information/influence; day-vote advice
    # favors nonwolves while still allowing strategic teammate votes by the LLM.
    out=[]; confirmed=set(hard.get('confirmed_wolves',[]))
    for a in choice.prompt.get('legal_actions',[]):
        aid=a.get('action_id'); label=str(a.get('label','')).strip().lower()
        if not isinstance(aid,str) or not aid.isdigit() or label=='abstain' or aid not in profiles: continue
        ans={'action_id':aid}
        try: choice.build(ans)
        except (ValueError,TypeError,KeyError,IndexError): continue
        prof=profiles[aid]; ally=int(aid) in confirmed
        score=0. if ally else 1.+.04*min(5,prof.get('public_message_count',0))
        if not ally and 'seer' in prof.get('claims',[]): score+=.45 if phase=='night_wolf' else .12
        out.append({'answer':ans,'score':round(score,3),'approach':'remove informed/influential threat' if phase=='night_wolf' else 'wolf-side vote pressure','flags':['ordinal teammate role-aware heuristic; unverified claim/influence; Manager may override']})
    return sorted(out,key=lambda r:(-r['score'],int(r['answer']['action_id']))) or base
