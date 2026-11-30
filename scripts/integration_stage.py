"""Protected staging only; reuse the §36.6 tree assembler.
A trusted launcher supplies the authenticated integrator, policy pin/digest and
required guard names. The launcher and refs must not be agent-writable.
No target promotion, identity enrollment, or final acceptance is implemented.
"""
import datetime as dt
import hashlib
import json
import os
import re
import select
import subprocess
import time
from pathlib import Path

from integration_train import assemble, git, need, oid

PREFIX = 'refs/heads/integration/staged/'
POLICY_PATH = 'mads/integration-policy.json'
REVIEW_PATH = 'mads/review.json'


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def unique(pairs):
    out = {}
    for k, v in pairs:
        need(k not in out, 'DUPLICATE_JSON_KEY')
        out[k] = v
    return out


def reject_constant(_):
    raise ValueError('INVALID_JSON_CONSTANT')


def read_json(repo, commit, path, digest=None):
    row = git(repo, 'ls-tree', commit, '--', path).decode().strip().split()
    need(len(row) == 4 and row[0] == '100644' and row[1] == 'blob' and row[3] == path, 'RECORD_NOT_REGULAR')
    size = int(git(repo, 'cat-file', '-s', row[2]))
    need(0 < size <= 1024 * 1024, 'RECORD_SIZE')
    raw = git(repo, 'cat-file', 'blob', row[2])
    need(digest is None or hashlib.sha256(raw).hexdigest() == digest, 'POLICY_DIGEST')
    return json.loads(raw, object_pairs_hook=unique, parse_constant=reject_constant)


def direct(repo, ref):
    need(type(ref) is str and ref.startswith('refs/heads/') and not any(c.isspace() for c in ref), 'REF_NAME')
    git(repo, 'check-ref-format', ref)
    rows = [x.split('\t') for x in git(repo, 'for-each-ref', '--format=%(refname)%09%(symref)%09%(objectname)', ref).decode().splitlines() if x.split('\t')[0] == ref]
    need(len(rows) == 1 and rows[0][1] == '' and oid(rows[0][2]), 'REF_MISSING_OR_SYMBOLIC')
    return rows[0][2]


def atomic_create(repo, checks, target, commit, deadline):
    """Git-mediated writers only. Recheck direct pins while locks are prepared."""
    need(re.fullmatch(re.escape(PREFIX)+r'[0-9a-f]{64}',target) and oid(commit) and target not in checks, 'STAGING_REF_ONLY')
    need(all(oid(sha) and direct(repo,r)==sha for r,sha in checks.items()), 'GUARD_DRIFT')
    env = {k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_REPLACE_OBJECTS='1')
    argv = ['git','--no-replace-objects','-C',str(repo),'update-ref','--no-deref','--stdin']
    sent_commit = False
    with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, bufsize=0) as p:
        def step(command, expected):
            p.stdin.write(command.encode()); p.stdin.flush()
            end = time.monotonic() + 5
            data = b''
            while len(data) < len(expected):
                remaining = end - time.monotonic()
                need(remaining > 0 and bool(select.select([p.stdout], [], [], remaining)[0]), 'REF_TRANSACTION_TIMEOUT')
                chunk = os.read(p.stdout.fileno(), len(expected)-len(data))
                need(bool(chunk), 'REF_TRANSACTION_FAILED')
                data += chunk
            need(data == expected, 'REF_TRANSACTION_FAILED')
        try:
            step('start\n', b'start: ok\n')
            commands = ''.join(f'verify {r} {sha}\n' for r,sha in sorted(checks.items()))
            step(commands+f'create {target} {commit}\nprepare\n', b'prepare: ok\n')
            need(all(direct(repo,r)==sha for r,sha in checks.items()), 'PREPARED_DRIFT')
            need(time.monotonic() < deadline, 'EXPIRED_WHILE_PREPARED')
            sent_commit = True
            step('commit\n', b'commit: ok\n')
            p.stdin.close()
            need(p.wait(timeout=5)==0 and direct(repo,target)==commit, 'POSTCOMMIT_DRIFT')
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            if sent_commit:
                raise ValueError('RECONCILE_REQUIRED:'+target) from exc
            raise
        finally:
            if p.poll() is None:
                p.kill(); p.wait(timeout=5)


def stage(repo, policy_ref, policy_commit, policy_digest, required_guards, actor, now=None):
    """Create one immutable staging ref; all authority remains in trusted adapter."""
    start = time.monotonic()
    now = now or dt.datetime.now(dt.timezone.utc)
    need(now.tzinfo is not None, 'CLOCK')
    repo = Path(repo).resolve(strict=True)
    need(git(repo,'rev-parse','--is-bare-repository').strip()==b'true', 'BARE_REQUIRED')
    need(type(policy_digest) is str and re.fullmatch(r'[0-9a-f]{64}',policy_digest), 'POLICY_DIGEST')
    need(type(policy_ref) is str and policy_ref.startswith('refs/heads/mads-policy/') and oid(policy_commit) and direct(repo,policy_ref)==policy_commit, 'POLICY_PIN')
    p = read_json(repo,policy_commit,POLICY_PATH,policy_digest)
    need(p['schema']=='mads.integration.stage.v1' and p['stop'] is False and p['mode'] in ('NORMAL','INTAKE_ONLY'), 'STOP_OR_POLICY')
    need(type(actor) is str and actor and p['integrator']==actor, 'INTEGRATOR')
    need(all(type(p[k]) is str and p[k] for k in ('project','train_id')), 'TRAIN_ID')
    expires = dt.datetime.fromisoformat(p['expires_utc'].replace('Z','+00:00'))
    need(expires.tzinfo is not None, 'CLOCK')
    seconds = (expires-now).total_seconds()
    need(0 < seconds <= 900, 'POLICY_EXPIRY')
    guards = p['guards']
    need(type(guards) is dict and 0 < len(guards) <= 128 and type(required_guards) in (list,tuple) and required_guards and set(required_guards)<=set(guards), 'MISSING_GUARDS')
    need(policy_ref not in guards and all(oid(x) for x in guards.values()), 'GUARD_PIN')
    need(all(not r.startswith(PREFIX) and direct(repo,r)==sha for r,sha in guards.items()), 'GUARD_DRIFT')
    base_ref, base = p['base_ref'], p['base']
    need(base_ref in guards and guards[base_ref]==base, 'BASE_GUARD')
    rows = p['submissions']
    need(type(rows) is list and 0 < len(rows) <= 32, 'BATCH_SIZE')
    for row in rows:
        s,r = row['source_ref'],row['review_ref']
        need(s.startswith('refs/heads/submission/') and r.startswith('refs/heads/mads-review/') and guards.get(s)==row['head'] and guards.get(r)==row['review_commit'], 'SOURCE_REVIEW_GUARD')
        need(row['kind'] in ('DEVELOP','FIX','INTAKE','QA','INTEGRATE','DOC','RECOVERY') and (p['mode']=='NORMAL' or row['kind']!='DEVELOP'), 'INTAKE_ONLY')
        record = read_json(repo,row['review_commit'],REVIEW_PATH)
        expected = dict(schema='mads.integration.review.v1',decision='APPROVE_STAGE',task=row['id'],head=row['head'],tree=git(repo,'rev-parse',row['head']+'^{tree}').decode().strip(),author=row['author'],reviewer=row['reviewer'],base=base,paths=row['paths'])
        need(record==expected, 'REVIEW_RECORD_MISMATCH')
    result = assemble(repo,base,rows)
    # Immutable ref is also the train receipt. Never replace it, even on retry.
    key = hashlib.sha256(canonical([p['project'],p['train_id']])).hexdigest()
    target = PREFIX+key
    receipt = dict(schema='mads.integration.receipt.v1',policy=policy_commit,policy_sha256=policy_digest,project=p['project'],train=p['train_id'],integrator=actor,tree=result['tree'],parents=result['parents'],submissions=sorted(rows,key=lambda x:x['id']))
    commit = git(repo,'commit-tree',result['tree'],*[a for h in result['parents'] for a in ('-p',h)],data=canonical(receipt)+b'\n').decode().strip()
    need(time.monotonic()<start+seconds, 'EXPIRED_BEFORE_PREPARE')
    atomic_create(repo,{**guards,policy_ref:policy_commit},target,commit,start+seconds)
    return dict(status='STAGED_NOT_ACCEPTED',ref=target,head=commit,tree=result['tree'],authority_granted=False,main_merge_authorized=False)
