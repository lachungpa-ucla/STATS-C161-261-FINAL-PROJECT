"""Evidence-indexed, bounded hypothesis support; not calibrated probabilities.

Soft claims are LLM assessments. Keep them separate from hard role evidence.
No numeric posterior is invented when observation likelihoods are unavailable.
"""
from collections import defaultdict

class HypothesisLedger:
    def __init__(self): self.by_key={}
    def update(self,findings,memory):
        valid_ids={e['id'] for e in memory.events}
        for item in findings[:4]:
            if not isinstance(item,dict): continue
            opponent=item.get('opponent'); pattern=item.get('pattern'); ids=item.get('evidence_ids',[])
            if not isinstance(opponent,str) or not isinstance(pattern,str) or not isinstance(ids,list): continue
            # No new evidence = no new support. Same evidence IDs do not accumulate.
            if not ids or not all(isinstance(i,str) and i in valid_ids for i in ids): continue
            key=(opponent[:80],tuple(sorted(set(ids))))
            self.by_key[key]={'opponent':opponent[:80],'pattern':pattern[:220], 'evidence_ids':list(key[1]),'confidence':item.get('confidence','low')}
        if len(self.by_key)>96:
            self.by_key=dict(list(self.by_key.items())[-96:])
    def context(self):
        by=defaultdict(list)
        for value in self.by_key.values(): by[value['opponent']].append(value)
        return {k:v[-3:] for k,v in list(by.items())[-16:]}
