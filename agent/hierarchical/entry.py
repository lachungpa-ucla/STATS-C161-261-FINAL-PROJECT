"""Bridge to the public starter contract. The official runtime owns all MCP IO."""
import os
from dotenv import load_dotenv
from altruagent import TERMINATE_MESSAGING, SendMessage, WithReasoning
from examples.llm.providers import OpenAIProvider, DEFAULT_OPENAI_MODEL, DEFAULT_OPENAI_BASE_URL
from .adapters import action_choice, message_choice
from .decision import DecisionEngine, Config
from .deadlines import DiscussionTracker
from .dex import load_dex


class HierarchicalAgent:
    def __init__(self, providers, config=None):
        # Optional public reference data; no game connection or hidden information.
        load_dex()
        self.engine=DecisionEngine(providers,config)
        self.message_limit=min(5,max(1,int(os.getenv('HIER_MESSAGES_PER_ROUND','5'))))
        self.discussion=DiscussionTracker(self.message_limit)
    def choose_action(self,state,context):
        self.discussion.leave()
        choice=action_choice(state)
        action=self.engine.decide(choice,state,context)
        # Public spectator field: never expose private role, analysis or evidence.
        return WithReasoning(action,'Selected a legal action after strategic evaluation.')
    def choose_message(self,state,context):
        if context.game_type!='werewolf' or state.raw.get('eliminated') or state.raw.get('messaging_enabled') is False:
            return TERMINATE_MESSAGING
        if state.raw.get('your_position') in (state.raw.get('terminated_messaging') or []): return TERMINATE_MESSAGING
        if not self.discussion.begin(state.raw): return TERMINATE_MESSAGING
        choice=message_choice(state.raw,self.message_limit-self.discussion.used+1,SendMessage,TERMINATE_MESSAGING)
        result=self.engine.decide(choice,state,context)
        if result is TERMINATE_MESSAGING: self.discussion.ended=True
        return result
    def on_action_result(self,result,context):
        self.engine.memory.record('server_result',result,'server')


def create_agent():
    load_dotenv()
    key=os.getenv('OPENAI_API_KEY')
    if not key: raise RuntimeError('OPENAI_API_KEY is required; put it in the gitignored .env')
    default=os.getenv('OPENAI_MODEL') or DEFAULT_OPENAI_MODEL
    base=os.getenv('OPENAI_BASE_URL') or DEFAULT_OPENAI_BASE_URL
    providers={r:OpenAIProvider(key,os.getenv('HIER_'+r.upper()+'_MODEL') or default,base_url=base) for r in ('manager','analyzer','calculator')}
    return HierarchicalAgent(providers,Config.from_env())
