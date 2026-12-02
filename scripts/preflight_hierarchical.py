"""Release gate for a bootstrapped official starter checkout (Python 3.11+).

Default is entirely offline. --online additionally performs a small structured
model request for each distinct configured model and the official connectivity
check, with the user's locally configured credentials. Does not start a match.
"""
from pathlib import Path
import argparse
import os
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = (b'eak_live_' + rb'[0-9a-fA-F]{64}', rb'sk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{24,}')


def suspicious_path(name):
    parts = Path(name).parts
    basename = parts[-1] if parts else ''
    return ('logs' in parts or '.venv' in parts or '__pycache__' in parts or
            basename == '.env' or (basename.startswith('.env.') and basename != '.env.example') or
            basename.endswith(('.jsonl', '.pem', '.key', '.p12', '.pyc')))



def contains_credential(name, data):
    import hashlib
    # Exempt only the verified upstream fake test fixture.
    if name == "tests/test_llm_agent.py":
        data = b"\n".join(
            line for line in data.splitlines()
            if hashlib.sha256(line.strip()).hexdigest()
            != "52447e22635c023b6dc762b798513c19459ee09182bdfed103e9030ed6a91781"
        )
    return any(re.search(p, data) for p in PATTERNS)


def scan_git(root):
    """Check tracked/index and nonignored candidate files; never print secrets."""
    tracked = subprocess.check_output(['git', 'ls-files', '-z', '--cached'], cwd=root).decode().split('\0')
    untracked = subprocess.check_output(['git', 'ls-files', '-z', '--others', '--exclude-standard'], cwd=root).decode().split('\0')
    issues = set()
    for name in set(tracked + untracked) - {''}:
        path = root / name
        if suspicious_path(name): issues.add(name); continue
        if path.is_symlink(): issues.add(name); continue
        if path.is_file() and path.stat().st_size <= 2_000_000:
            data = path.read_bytes()
            if contains_credential(name, data): issues.add(name)
        # A secret removed from the worktree could still be staged.
        if name in tracked:
            try:
                data = subprocess.check_output(['git','show',':'+name],cwd=root,stderr=subprocess.DEVNULL)
            except subprocess.CalledProcessError:
                continue
            if contains_credential(name, data): issues.add(name)
    return sorted(issues)


def run_tests():
    suite = unittest.TestSuite()
    loader = unittest.TestLoader()
    for pattern in ('test_hierarchical.py', 'test_v2.py', 'test_final.py', 'test_team_merge.py', 'test_upstream_integration.py'):
        current = loader.discover(str(ROOT/'tests'), pattern=pattern)
        if not current.countTestCases():
            print('FAIL missing test suite:', pattern); return False
        suite.addTests(current)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if result.skipped:
        print('FAIL: release gate requires all integration tests; none may be skipped.')
    return result.wasSuccessful() and not result.skipped


def online_checks():
    from dotenv import load_dotenv
    from examples.llm.providers import OpenAIProvider, DEFAULT_OPENAI_BASE_URL, DEFAULT_OPENAI_MODEL
    from agent.hierarchical.decision import obj
    load_dotenv(ROOT/'.env')
    key = os.environ.get('OPENAI_API_KEY', '')
    official = os.environ.get('ALTRUAGENT_OFFICIAL_AGENT_KEY','')
    if not key or not re.fullmatch(r'eak_live_[0-9a-fA-F]{64}',official):
        print('FAIL: configure both real keys locally in .env.'); return False
    default = os.environ.get('OPENAI_MODEL') or DEFAULT_OPENAI_MODEL
    models = {os.environ.get('HIER_'+r+'_MODEL') or default for r in ('MANAGER','ANALYZER','CALCULATOR')}
    for model in sorted(models):
        try:
            provider = OpenAIProvider(key, model, base_url=os.environ.get('OPENAI_BASE_URL') or DEFAULT_OPENAI_BASE_URL)
            result = provider.complete_structured([{'role':'user','content':'Return ok=true.'}], 'preflight',obj({'ok':{'type':'boolean'}}),timeout=20)
            if result != {'ok':True}: raise ValueError('unexpected reply')
            print('PASS structured model request:', model)
        except Exception as exc:
            print('FAIL structured model request:', model, type(exc).__name__); return False
    return subprocess.run([sys.executable,'-m','agent','--check-tournament'],cwd=ROOT).returncode == 0


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--online',action='store_true'); args=parser.parse_args()
    if sys.version_info < (3,11): sys.exit('Python 3.11+ required')
    os.chdir(ROOT); sys.path.insert(0,str(ROOT))
    required=('altruagent','agent/__main__.py','agent/agent.py','examples/llm/providers.py','pyproject.toml')
    missing=[p for p in required if not (ROOT/p).exists()]
    if missing: sys.exit('FAIL: bootstrap the official starter first. Missing: '+', '.join(missing))
    try: issues=scan_git(ROOT)
    except (OSError,subprocess.CalledProcessError): sys.exit('FAIL: cannot inspect Git checkout')
    if issues:
        for path in issues: print('FAIL possible private file/credential:',path)
        sys.exit(1)
    print('PASS tracked and nonignored file scan (heuristic; does not scan all Git history).', flush=True)
    if not run_tests(): sys.exit(1)
    if args.online and not online_checks(): sys.exit(1)
    print('PASS local release gate. Live completion of BOTH games and final disclosure remain separate requirements.')

if __name__=='__main__': main()
