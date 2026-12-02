"""Use documented server draft timestamp and messaging countdown conservatively."""
from datetime import datetime, timezone
import time, math

def server_remaining(raw,kind,now=None):
    """Return known seconds left, or None. Only documented field names.
    Timestamp may be ISO 8601 or numeric epoch seconds/milliseconds.
    Local wall clock skew is possible; reserve a margin at caller.
    """
    if kind=='message':
        x=raw.get('messaging_seconds_left')
        return max(0.,float(x)) if type(x) in (int,float) and math.isfinite(x) else None
    obs=raw.get('observation')
    if not isinstance(obs,dict): return None
    # Documented per-decision and total battle bank. Team preview does not use bank.
    clock=obs.get('clock')
    if isinstance(clock,dict):
        vals=[clock.get('decision_seconds_left')]
        if kind!='select_lineup': vals.append(clock.get('bank_seconds_left'))
        vals=[float(x) for x in vals if type(x) in (int,float) and math.isfinite(x)]
        if vals: return max(0.,min(vals))
    ts=obs.get('decision_deadline_at')
    try:
        if isinstance(ts,str):
            d=datetime.fromisoformat(ts.replace('Z','+00:00'))
            if d.tzinfo is None: return None
            ts=d.timestamp()
        elif type(ts) in (int,float) and math.isfinite(ts):
            if ts>1e12: ts/=1000
            if ts<1e9: return None
        else: return None
        return max(0.,ts-(time.time() if now is None else now))
    except (ValueError,OverflowError,OSError): return None

class DiscussionTracker:
    """One discussion window per day. Never reset just because chat changes state_version."""
    def __init__(self,limit=5): self.limit=limit; self.used=0; self.ended=False; self.active=False; self.day=None
    def leave(self): self.active=False
    def begin(self,raw):
        gs=raw.get('game_state') or {}; day=gs.get('day') if isinstance(gs,dict) else None
        # Day field is optional; transition from choose_action is reliable boundary.
        if not self.active or (day is not None and self.day is not None and day!=self.day):
            self.used=0; self.ended=False; self.active=True
        if day is not None: self.day=day
        # The documented window transcript includes our own previously sent chats.
        # On a restarted match process recover the used quota, not a fresh five.
        own=raw.get('your_position'); messages=raw.get('new_messages')
        if type(own) is int and isinstance(messages,list):
            seen=set()
            for i,m in enumerate(messages):
                if isinstance(m,dict) and m.get('sender')==own and m.get('type')=='chat':
                    key=m.get('seq',m.get('message_id',i))
                    if isinstance(key,(str,int)): seen.add(key)
            self.used=max(self.used,len(seen))
        if self.ended or self.used>=self.limit: return False
        self.used+=1; return True
