"""Summarize opt-in telemetry without printing private observation content."""
import argparse,json,statistics
from collections import Counter
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('directory',type=Path,nargs='?',default=Path('logs'));a=p.parse_args()
    grouped={}
    for path in a.directory.glob('match-*.jsonl'):
        with path.open(encoding='utf-8') as f:
            for line in f:
                try: r=json.loads(line)
                except ValueError: continue
                if r.get('kind')!='decision_metrics': continue
                d=r['data']; grouped.setdefault(f"{d.get('game','unknown')}/{d['decision']}",[]).append(d)
    if not grouped: print('No decision metrics found; enable HIER_LOG_METRICS=1 in test matches.'); return
    for kind,rows in sorted(grouped.items()):
        times=sorted(r['elapsed_seconds'] for r in rows); p95=times[max(0,int(.95*len(times)+.999)-1)]
        print(f'{kind}: n={len(times)}, median={statistics.median(times):.3f}s, p95={p95:.3f}s, max={max(times):.3f}s, sources={dict(Counter(r["source"] for r in rows))}')
if __name__=='__main__': main()
