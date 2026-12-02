"""Opt-in local match diagnostics, never sent to server or included in repo."""
import json, os, uuid
from pathlib import Path
from .memory import clean

class Telemetry:
    def __init__(self):
        self.path=None; self.capture=os.getenv('HIER_CAPTURE_STATE','0')=='1'
        if self.capture or os.getenv('HIER_LOG_METRICS','0')=='1':
            self.path=Path('logs')/f'match-{uuid.uuid4().hex}.jsonl'
            try: self.path.parent.mkdir(exist_ok=True)
            except OSError: self.path=None
    def write(self,kind,data):
        if not self.path: return
        try:
            with self.path.open('a',encoding='utf-8') as f: f.write(json.dumps({'kind':kind,'data':clean(data)},ensure_ascii=False,default=str)+'\n')
        except (OSError,ValueError,TypeError): pass # never interrupt play for logging
