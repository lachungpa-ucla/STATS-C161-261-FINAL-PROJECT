"""Independent orchestration layer. Choice objects come from official starter adapters."""
from copy import deepcopy
from dataclasses import dataclass
import math, os, queue, re, threading, time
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
        def seconds(key, default, cap):
            value = float(os.getenv(key, str(default)))
            if not math.isfinite(value):
                raise ValueError(f"{key} must be finite")
            return min(cap, max(2., value))
        return cls(
            mode,
            seconds('HIER_DRAFT_SECONDS', 8, 12),
            seconds('HIER_PREVIEW_SECONDS', 18, 65),
            seconds('HIER_BATTLE_SECONDS', 9, 35),
            seconds('HIER_WEREWOLF_SECONDS', 10, 30),
        )

def error_diagnostic(exc):
    """Classify exception chains without exporting exception text or request data."""
    chain = []
    seen = set()
    current = exc
    while current is not None and id(current) not in seen and len(chain) < 8:
        seen.add(id(current))
        chain.append(current)
        current = current.__cause__ or current.__context__
    text = ' '.join(type(e).__name__ + ' ' + str(e) for e in chain).lower()
    status = None
    for error in chain:
        for owner in (error, getattr(error, 'response', None)):
            for attr in ('status_code', 'status', 'code'):
                value = getattr(owner, attr, None)
                if type(value) is int and 400 <= value <= 599:
                    status = value
                    break
            if status is not None:
                break
        if status is not None:
            break
    if status is None:
        match = re.search(r'\b(?:http(?: error| status)?|status(?:_code| code)?)\s*[:=]?\s*([45]\d{2})\b', text)
        if match:
            status = int(match.group(1))
    if 'insufficient_quota' in text or 'exceeded your current quota' in text:
        category = 'insufficient_quota'
    elif status == 429 or 'rate limit' in text or 'ratelimit' in text:
        category = 'rate_limit'
    elif status == 401 or 'invalid_api_key' in text or 'authenticationerror' in text:
        category = 'authentication'
    elif status == 403:
        category = 'permission'
    elif status == 404:
        category = 'not_found'
    elif status is not None and status >= 500:
        category = 'server_error'
    elif 'timeout' in text or 'timed out' in text or status == 408:
        category = 'timeout'
    elif 'schema' in text and (status == 400 or 'invalid' in text or 'unsupported' in text):
        category = 'schema_error'
    elif status == 400:
        category = 'bad_request'
    elif 'refusal' in text or 'refused' in text or 'content_filter' in text:
        category = 'refusal'
    elif 'jsondecodeerror' in text or 'invalid json' in text:
        category = 'invalid_json'
    elif 'connection' in text or 'network' in text or 'urlerror' in text:
        category = 'connection'
    else:
        category = 'unclassified'
    return {'category': category, 'http_status': status,
            'exception_types': [type(e).__name__ for e in chain]}


@dataclass(frozen=True)
class StageResult:
    value: object = None
    latency: float | None = None
    status: str = 'not_started'
    finished_at: float | None = None


class DecisionEngine:
    def __init__(self,providers,config=None,log=print):
        self.providers=providers; self.config=config or Config.from_env(); self.log=log; self.memory=Memory(); self.busy={r:threading.Lock() for r in providers}; self.total_battle_seconds=0.; self.metrics=[]; self.role_features={}; self.hypotheses=HypothesisLedger(); self.telemetry=Telemetry()
        self._telemetry_lock = threading.Lock()
        self._decision_id = 0

    def _event(self, kind, data):
        # A late provider thread can still emit diagnostics after a decision ends.
        # Serialize local JSONL writes, and never let logging interfere with play.
        try:
            with self._telemetry_lock:
                self.telemetry.write(kind, data)
        except Exception:
            pass

    def _safe_log(self, message):
        try:
            self.log(message)
        except Exception:
            pass

    def _model(self, role):
        name = getattr(self.providers[role], 'model', None)
        if not isinstance(name, str):
            name = os.getenv('HIER_'+role.upper()+'_MODEL') or os.getenv('OPENAI_MODEL') or 'unknown'
        # Do not expose arbitrary provider object representations or credentials.
        return name if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/-]{0,100}', name) and not name.startswith(('sk-', 'eak_live_', 'key_')) else 'unknown'

    def _launch(self, role, game, data, schema, deadline, decision_id):
        q = queue.Queue(maxsize=1)
        if deadline-time.monotonic() < .4:
            q.put(StageResult(status='skipped_short_budget')); return q
        if not self.busy[role].acquire(blocking=False):
            q.put(StageResult(status='skipped_busy')); return q
        # Snapshot the payload before the worker starts: the Manager later
        # modifies data, and a delayed worker must not see a different prompt.
        try:
            payload = dumps(data)
            messages = [{'role':'system','content':system(role,game)+'\n'+data.get('phase_guidance','')},
                        {'role':'user','content':payload}]
        except Exception:
            self.busy[role].release()
            q.put(StageResult(status='serialization_error')); return q
        model = self._model(role)
        def work():
            start = time.monotonic()
            timeout = max(0., deadline-start)
            diagnostic = None
            try:
                if timeout < .2:
                    outcome = StageResult(status='skipped_short_budget')
                else:
                    result = self.providers[role].complete_structured(messages, f'hier_{role}', schema, timeout=timeout)
                    finished = time.monotonic()
                    outcome = StageResult(result, finished-start, 'returned', finished)
            except Exception as exc:
                finished = time.monotonic()
                try:
                    diagnostic = error_diagnostic(exc)
                except Exception:
                    diagnostic = {'category':'unclassified','http_status':None,'exception_types':[type(exc).__name__]}
                outcome = StageResult(None, finished-start, 'provider_error', finished)
            finally:
                self.busy[role].release()
            # Publish the result before doing disk or terminal IO.
            q.put_nowait(outcome)
            if diagnostic is not None:
                record = {'decision_id':decision_id, 'role':role, 'game':game,
                          'decision':data.get('decision'), 'model':model,
                          'elapsed_seconds':round(outcome.latency,3),
                          'timeout_seconds':round(timeout,3), **diagnostic}
                self._event('provider_error', record)
                self._safe_log(f"[hier] {role} failed ({diagnostic['category']}, HTTP {diagnostic['http_status']}, {outcome.latency:.2f}/{timeout:.2f}s, decision #{decision_id})")
        try:
            threading.Thread(target=work,daemon=True).start()
        except Exception:
            self.busy[role].release()
            q.put(StageResult(status='worker_start_error'))
        return q

    def _receive(self, q, deadline):
        try:
            result = q.get(timeout=max(0., deadline-time.monotonic()))
        except queue.Empty:
            return StageResult(status='local_deadline')
        if result.finished_at is not None and result.finished_at > deadline:
            return StageResult(latency=result.latency,status='local_deadline')
        return result

    def _specialist_data(self, role, game, data, seconds):
        """Keep all current legal choices and authoritative role evidence.

        Only shorten redundant history for tight Pokémon decisions. The Manager
        always receives the full original context. These are prompt hints, not
        hard output token limits; the provider contract is unchanged.
        """
        out = dict(data)
        if game.startswith('pokemon') and seconds < 10:
            history = dict(data['history'])
            # Current state is already included independently; old snapshots
            # are the biggest source of repeated board descriptions.
            for name, limit in (('recent_states',1800),('recent_messages',1600),
                                ('prior_own_decisions',1500),('speaker_profiles',1200)):
                if name in history:
                    history[name] = compact(history[name],limit)
            out['history'] = history
            out['phase_guidance'] += ('\nFast decision: return the most important '
                + ('one or two evidence-backed findings and one prediction; use short phrases.' if role=='analyzer'
                   else 'one or two distinct legal candidates, best first; benefit and risk at most one short phrase each.'))
        return out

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
        self._decision_id += 1
        decision_id = self._decision_id
        if not (game.startswith('pokemon') or game=='werewolf'): raise ValueError('Unsupported game')
        raw=self.memory.observe(state); schema=answer_schema(choice)
        if self.telemetry.capture: self._event('seat_visible_state',{'decision_id':decision_id,'game':game,'state':raw,'choice':choice.prompt,'messages':self.memory.messages[-10:]})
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

        stage_status = {}
        timing = {'decision_id':decision_id,'phase':state.phase,'budget_seconds':round(budget,3),
                  'preparation_seconds':round(time.monotonic()-start,3),
                  'models':{r:self._model(r) for r in self.providers}, 'mode':self.config.mode}

        def valid(answer):
            if not matches(answer,schema): return None
            try: return (choice.build(answer),answer)
            except (ValueError,TypeError,KeyError,IndexError): return None
        # Single forced discrete action: safe fast path, no strategic choice to make.
        options=schema.get('properties',{}).get('action_id',{}).get('enum',[])
        if len(options)==1:
            pair=valid({'action_id':options[0]})
            if pair is not None: return self._finish(pair,choice,start,game,'forced',{},stage_status,timing)
        def computed_fallback():
            # Never pretend heuristics are an optimal action. For hard-evidence ties,
            # preserve adapter fallback unless it is demonstrably lower-ranked.
            for row in ranked:
                pair=valid(row['answer'])
                if pair is not None: return pair
            return None
        if deadline-time.monotonic()<1:
            pair=computed_fallback()
            return self._finish(pair,choice,start,game,'computed_deadline' if pair else 'deadline',{},stage_status,timing)
        mode=self.config.mode; stages={}; candidates=[]
        # Keep the established 45% split for Pokémon. Werewolf has more
        # headroom for deduction; preserve at least ~45% for the Manager.
        fraction = .45 if game.startswith('pokemon') else .55
        sub_end=min(deadline-.5,start+budget*fraction)
        sub_timeout=max(0,sub_end-time.monotonic()); qs={}
        timing['specialist_budget_seconds'] = round(sub_timeout,3)
        for role, enabled, schema_for_role in (
            ('analyzer', mode in ('full','no_calculator'), ANALYSIS_SCHEMA),
            ('calculator', mode in ('full','no_analyzer'), candidate_schema(choice)),
        ):
            if not enabled:
                stage_status[role]='disabled'
            elif role=='analyzer' and self.memory.revision==self.memory.analysis_revision:
                stage_status[role]='cached'
            elif sub_end-time.monotonic()<.5 or (budget<2 and mode=='full'):
                stage_status[role]='skipped_short_budget'
            else:
                qs[role]=self._launch(role,game,self._specialist_data(role,game,data,sub_timeout),schema_for_role,sub_end,decision_id)
        for role,q in qs.items():
            outcome=self._receive(q,sub_end)
            result,latency=outcome.value,outcome.latency
            stages[role]=latency; stage_status[role]=outcome.status
            if role=='analyzer' and result is not None and matches(result,ANALYSIS_SCHEMA):
                self.memory.analysis={'findings':result['findings'][:4],'predictions':result['predictions'][:3],'uncertainties':result['uncertainties'][:2]}
                self.hypotheses.update(self.memory.analysis['findings'],self.memory)
                self.memory.analysis_revision=self.memory.revision
                stage_status[role]='valid'
            elif role=='analyzer' and outcome.status=='returned':
                stage_status[role]='invalid_response'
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
                stage_status[role]='valid' if candidates else 'no_valid_candidates'
            elif role=='calculator' and outcome.status=='returned':
                stage_status[role]='invalid_response'
        data['opponent_analysis']=compact(self.memory.analysis,3000)
        data['opponent_evidence_ledger']=compact(self.hypotheses.context(),3500)
        data['candidate_actions']=[c for _,c in candidates]
        if self.telemetry.capture:
            timing['_private'] = {'opponent_analysis':deepcopy(self.memory.analysis),
                                  'candidate_actions':deepcopy(data['candidate_actions'])}
        left=deadline-time.monotonic()
        timing['manager_budget_seconds']=round(max(0,left-.15),3)
        manager_end=deadline-.15
        outcome=self._receive(self._launch('manager',game,data,schema,manager_end,decision_id),manager_end)
        stages['manager']=outcome.latency; pair=valid(outcome.value)
        stage_status['manager']='valid' if pair is not None else ('invalid_response' if outcome.status=='returned' else outcome.status)
        if pair is not None: return self._finish(pair,choice,start,game,'manager',stages,stage_status,timing)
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
                        if pair: return self._finish(pair,choice,start,game,'computed_fallback',stages,stage_status,timing)
                    else: candidates=viable
            return self._finish(candidates[0][0],choice,start,game,'calculator_fallback',stages,stage_status,timing)
        pair=computed_fallback()
        return self._finish(pair,choice,start,game,'computed_fallback' if pair else 'adapter_fallback',stages,stage_status,timing)
    def _finish(self,pair,choice,start,game,source,stages,stage_status=None,timing=None):
        elapsed=time.monotonic()-start
        if game.startswith('pokemon') and choice.kind=='doubles_turn': self.total_battle_seconds+=elapsed
        stage_status=stage_status or {}
        timing=dict(timing or {})
        private=timing.pop('_private',{})
        self.metrics.append({'game':game,'decision':choice.kind,'source':source,'elapsed_seconds':round(elapsed,3),'stages':stages,'stage_status':stage_status,**timing})
        self._event('decision_metrics',self.metrics[-1])
        details=' | '.join(f'{role}: {status}' + (f' ({stages[role]:.2f}s)' if stages.get(role) is not None else '') for role,status in stage_status.items())
        self._safe_log(f'[hier] #{timing.get("decision_id","?")} {choice.kind} {source} {elapsed:.2f}s / {timing.get("budget_seconds",0):.2f}s | {details}')
        if pair is None:
            value=choice.fallback(); self.memory.record(choice.kind,{'fallback':True},source)
            if self.telemetry.capture:
                self._event('decision_outcome',{'decision_id':timing.get('decision_id'),'game':game,'source':source,'adapter_fallback':True,**private})
            return value
        value,answer=pair; self.memory.record(choice.kind,answer,source)
        if self.telemetry.capture:
            self._event('decision_outcome',{'decision_id':timing.get('decision_id'),'game':game,'source':source,'selected_answer':answer,**private})
        return value
