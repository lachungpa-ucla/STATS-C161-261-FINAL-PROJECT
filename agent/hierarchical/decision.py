"""Independent orchestration layer. Choice objects come from official starter adapters."""
from copy import deepcopy
from dataclasses import dataclass
import os, queue, threading, time
from .memory import Memory, compact, dumps, clean
from .prompts import system, APPROACHES, PHASE_GUIDANCE
from .statistics import werewolf_features, werewolf_candidates
from .mechanics import pokemon_features
from .tactics import pokemon_candidates, tactical_shortlist, lineup_candidates, draft_candidates
from .deadlines import server_remaining
from .beliefs import HypothesisLedger
from .dex import reference_for_choice
from .telemetry import Telemetry
from . import team_pokemon, team_werewolf

def obj(props): return {'type':'object','properties':props,'required':list(props),'additionalProperties':False}
STR={'type':'string'}
FINDING=obj({'opponent':STR,'pattern':STR,'evidence_ids':{'type':'array','items':STR},'confidence':{'type':'string','enum':['low','medium','high']}})
ANALYSIS_SCHEMA=obj({'findings':{'type':'array','items':FINDING},'predictions':{'type':'array','items':STR},'uncertainties':{'type':'array','items':STR}})

def answer_schema(choice):
    schema=deepcopy(choice.schema)
    schema['properties'].pop('reasoning_summary',None)
    schema['required']=[k for k in schema['required'] if k!='reasoning_summary']
    return schema

def candidate_schema(choice):
    return obj({'candidates':{'type':'array','items':obj({'approach':STR,'benefit':STR,'risk':STR,'answer':answer_schema(choice)})}})

def matches(value,schema):
    """Local check for the restricted subset of JSON Schema used by starter."""
    typ=schema.get('type'); types=typ if isinstance(typ,list) else [typ]
    checks={'object':lambda: isinstance(value,dict),'array':lambda:isinstance(value,list),'string':lambda:isinstance(value,str),'integer':lambda:type(value) is int,'number':lambda:type(value) in (float,int),'null':lambda:value is None,'boolean':lambda:type(value) is bool}
    if typ is not None and not any(checks.get(t,lambda:False)() for t in types): return False
    if 'enum' in schema and value not in schema['enum']: return False
    if isinstance(value,dict) and 'properties' in schema:
        p=schema['properties']
        if not set(schema.get('required',[]))<=set(value): return False
        if schema.get('additionalProperties') is False and set(value)-set(p): return False
        return all(matches(v,p[k]) for k,v in value.items() if k in p)
    if isinstance(value,list) and 'items' in schema: return all(matches(v,schema['items']) for v in value)
    return True

@dataclass(frozen=True)
class Config:
    mode:str='full' # full, manager, no_analyzer, no_calculator
    draft_seconds:float=8.0
    preview_seconds:float=18.0
    battle_seconds:float=9.0
    werewolf_seconds:float=10.0
    max_candidates:int=4
    @classmethod
    def from_env(cls):
        mode=os.getenv('HIER_MODE','full')
        if mode not in {'full','manager','no_analyzer','no_calculator'}: raise ValueError('invalid HIER_MODE')
        def seconds(key,default,cap): return min(cap,max(2.,float(os.getenv(key,str(default)))))
        return cls(mode,seconds('HIER_DRAFT_SECONDS',8,10),seconds('HIER_PREVIEW_SECONDS',18,40),seconds('HIER_BATTLE_SECONDS',9,35),seconds('HIER_WEREWOLF_SECONDS',10,25))

class DecisionEngine:
    def __init__(self,providers,config=None,log=print):
        self.providers=providers; self.config=config or Config.from_env(); self.log=log; self.memory=Memory(); self.busy={r:threading.Lock() for r in providers}; self.total_battle_seconds=0.; self.metrics=[]; self.role_features={}; self.hypotheses=HypothesisLedger(); self.telemetry=Telemetry()
    def _launch(self,role,game,data,schema,timeout):
        q=queue.Queue(maxsize=1)
        if timeout<0.4 or not self.busy[role].acquire(blocking=False):
            q.put((None,None)); return q
        def work():
            start=time.monotonic()
            try:
                result=self.providers[role].complete_structured([{'role':'system','content':system(role,game)+'\n'+data.get('phase_guidance','')},{'role':'user','content':dumps(data)}],f'hier_{role}',schema,timeout=max(.2,timeout))
                q.put((result,time.monotonic()-start))
            except Exception as exc:
                # Do not log provider exception bodies, private game data or secrets.
                q.put((None,time.monotonic()-start)); self.log(f'[hier] {role} failed ({type(exc).__name__})')
            finally: self.busy[role].release()
        threading.Thread(target=work,daemon=True).start(); return q
    def _receive(self,q,deadline):
        try: return q.get(timeout=max(0,deadline-time.monotonic()))
        except queue.Empty: return None,None
    def _budget(self,game,state,kind):
        c=self.config
        if game.startswith('pokemon'):
            if state.phase=='draft': b=c.draft_seconds
            elif kind=='select_lineup': b=c.preview_seconds
            else: b=min(c.battle_seconds,max(0.,(380.-self.total_battle_seconds)/10.))
        else: b=c.werewolf_seconds
        remaining=server_remaining(state.raw,kind)
        if game.startswith('pokemon') and kind=='doubles_turn':
            obs=state.raw.get('observation') or {}; clock=obs.get('clock') if isinstance(obs,dict) else None
            if isinstance(clock,dict) and type(clock.get('bank_seconds_left')) in (float,int):
                # Spend conservatively when the actual bank is low, not just local elapsed time.
                bank=float(clock['bank_seconds_left']); b=min(b,max(0.,(bank-6.)/5.))
        return min(b,max(0.,remaining-1.5)) if remaining is not None else b
    def decide(self,choice,state,context):
        start=time.monotonic(); game=context.game_type or ''
        if not (game.startswith('pokemon') or game=='werewolf'): raise ValueError('Unsupported game')
        raw=self.memory.observe(state); schema=answer_schema(choice)
        if self.telemetry.capture: self.telemetry.write('seat_visible_state',{'game':game,'state':raw,'choice':choice.prompt,'messages':self.memory.messages[-10:]})
        budget=self._budget(game,state,choice.kind); deadline=start+budget
        phase=raw.get('game_state',{}); phase=phase.get('phase') if isinstance(phase,dict) else None
        key='message' if choice.kind=='message' else (state.phase if game.startswith('pokemon') and state.phase=='draft' else phase or choice.kind)
        data={'game':game,'phase':state.phase,'subphase':phase,'seat':context.seat_position,'decision':choice.kind,
              'current_state':compact(raw,18000),'legal_choice':clean(choice.prompt),'history':self.memory.context(),
              'approaches':APPROACHES.get(key,APPROACHES.get(choice.kind,[])),
              'phase_guidance':PHASE_GUIDANCE.get(key,PHASE_GUIDANCE.get(choice.kind,'')),
              'opponent_evidence_ledger':compact(self.hypotheses.context(),3500),
              'previous_opponent_analysis':compact(self.memory.analysis,2400),'time_budget_seconds':round(budget,2)}
        if game=='werewolf':
            self.role_features=werewolf_features(raw,choice,self.role_features)
            data['hard_evidence_model']=self.role_features
            ranked=werewolf_candidates(choice,self.role_features,raw)
            team_context=team_werewolf.features(raw,self.memory,self.role_features)
            data['teammate_werewolf_analysis']=compact(team_context,7500)
            ranked=team_werewolf.rank(choice,raw,self.role_features,team_context,ranked)
        else:
            reference=reference_for_choice(choice,raw)
            data['dex_reference']=reference
            ranked=(draft_candidates(choice,raw,reference) if state.phase=='draft' else lineup_candidates(choice,reference) if choice.kind=='select_lineup' else pokemon_candidates(choice,raw,reference))
            team_context=team_pokemon.context(choice,raw,reference)
            data['teammate_pokemon_analysis']=compact(team_context,9000)
            if choice.kind=='select_lineup': ranked=team_pokemon.rerank_lineup(ranked,raw,reference)
            elif choice.kind=='doubles_turn': ranked=team_pokemon.rerank_battle(ranked,team_context)
            data['legal_combinatorics']={'validated_joint_options':len(ranked)} if choice.kind=='doubles_turn' else pokemon_features(choice)
        data['computed_candidates']=tactical_shortlist(ranked,6) if game.startswith('pokemon') else ranked[:8]
        data['computed_candidate_note']='Ordinal tactical hints or uniform hard-evidence metrics; not win probabilities. All legal options remain available.'

        def valid(answer):
            if not matches(answer,schema): return None
            try: return (choice.build(answer),answer)
            except (ValueError,TypeError,KeyError,IndexError): return None
        # Single forced discrete action: safe fast path, no strategic choice to make.
        options=schema.get('properties',{}).get('action_id',{}).get('enum',[])
        if len(options)==1:
            pair=valid({'action_id':options[0]})
            if pair is not None: return self._finish(pair,choice,start,game,'forced',{})
        def computed_fallback():
            # Never pretend heuristics are an optimal action. For hard-evidence ties,
            # preserve adapter fallback unless it is demonstrably lower-ranked.
            for row in ranked:
                pair=valid(row['answer'])
                if pair is not None: return pair
            return None
        if budget<1:
            pair=computed_fallback()
            return self._finish(pair,choice,start,game,'computed_deadline' if pair else 'deadline',{})
        mode=self.config.mode; stages={}; candidates=[]
        # Reserve about half of the time for the final manager decision.
        sub_end=min(deadline-.5,start+budget*.45)
        sub_timeout=max(0,sub_end-time.monotonic()); qs={}
        # Very short windows are better spent on a single manager request.
        if mode in ('full','no_calculator') and self.memory.revision!=self.memory.analysis_revision and sub_timeout>=.5 and (budget>=2 or mode!='full'):
            qs['analyzer']=self._launch('analyzer',game,data,ANALYSIS_SCHEMA,sub_timeout)
        if mode in ('full','no_analyzer') and sub_timeout>=.5 and (budget>=2 or mode!='full'):
            qs['calculator']=self._launch('calculator',game,data,candidate_schema(choice),sub_timeout)
        for role,q in qs.items():
            result,latency=self._receive(q,sub_end); stages[role]=latency
            if role=='analyzer' and result is not None and matches(result,ANALYSIS_SCHEMA):
                self.memory.analysis={'findings':result['findings'][:4],'predictions':result['predictions'][:3],'uncertainties':result['uncertainties'][:2]}
                self.hypotheses.update(self.memory.analysis['findings'],self.memory)
                self.memory.analysis_revision=self.memory.revision
            if role=='calculator' and isinstance(result,dict) and isinstance(result.get('candidates'),list):
                seen=set()
                for candidate in result['candidates'][:12]:
                    if not isinstance(candidate,dict): continue
                    answer=candidate.get('answer'); pair=valid(answer)
                    if pair is None: continue
                    fingerprint=dumps(answer)
                    if fingerprint in seen: continue
                    seen.add(fingerprint)
                    candidates.append((pair,{'answer':answer,'approach':str(candidate.get('approach',''))[:100],'benefit':str(candidate.get('benefit',''))[:220],'risk':str(candidate.get('risk',''))[:220]}))
                    if len(candidates)>=self.config.max_candidates: break
        data['opponent_analysis']=compact(self.memory.analysis,3000)
        data['opponent_evidence_ledger']=compact(self.hypotheses.context(),3500)
        data['candidate_actions']=[c for _,c in candidates]
        left=deadline-time.monotonic()
        result,latency=self._receive(self._launch('manager',game,data,schema,max(0,left-.1)),deadline)
        stages['manager']=latency; pair=valid(result)
        if pair is not None: return self._finish(pair,choice,start,game,'manager',stages)
        if candidates:
            # Prefer an LLM-evaluated candidate; if a candidate votes for a known
            # innocent/checked player, avoid it on fallback when stronger evidence exists.
            if game=='werewolf' and ranked:
                scores={dumps(row['answer']):row['score'] for row in ranked}
                best=ranked[0]['score']
                if best>0:
                    viable=[c for c in candidates if scores.get(dumps(c[0][1]),0)>0]
                    if not viable:
                        pair=computed_fallback()
                        if pair: return self._finish(pair,choice,start,game,'computed_fallback',stages)
                    else: candidates=viable
            return self._finish(candidates[0][0],choice,start,game,'calculator_fallback',stages)
        pair=computed_fallback()
        return self._finish(pair,choice,start,game,'computed_fallback' if pair else 'adapter_fallback',stages)
    def _finish(self,pair,choice,start,game,source,stages):
        elapsed=time.monotonic()-start
        if game.startswith('pokemon') and choice.kind=='doubles_turn': self.total_battle_seconds+=elapsed
        self.metrics.append({'game':game,'decision':choice.kind,'source':source,'elapsed_seconds':round(elapsed,3),'stages':stages})
        self.telemetry.write('decision_metrics',self.metrics[-1])
        self.log(f'[hier] {choice.kind} {source} {elapsed:.2f}s')
        if pair is None:
            value=choice.fallback(); self.memory.record(choice.kind,{'fallback':True},source); return value
        value,answer=pair; self.memory.record(choice.kind,answer,source); return value
