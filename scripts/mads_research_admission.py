#!/usr/bin/env python3
"""Reference queue-to-research admission; NOT a deployed source writer.
Trusted launcher, canonical bare Git and protected refs/digest are required.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from mads_research_gate import blob, decode, git, need, oid, verify, words

PREFIX = 'refs/heads/mads-research-admission/'


def direct(repo, ref):
    need(type(ref) is str and ref.startswith('refs/heads/') and not ref.startswith(PREFIX), 'REF_SCOPE')
    git(repo, 'check-ref-format', ref)
    rows = git(repo, 'for-each-ref', '--format=%(refname)%09%(symref)%09%(objectname)', ref).decode().splitlines()
    matches = [row.split('\t') for row in rows if row.split('\t')[0] == ref]
    need(len(matches) == 1 and matches[0][1] == '' and oid(matches[0][2]), 'REF_MISSING_OR_SYMBOLIC')
    tip = matches[0][2]
    need(git(repo, 'cat-file', '-t', tip).strip() == b'commit', 'REF_NOT_COMMIT')
    return tip


def instant(v):
    t = dt.datetime.fromisoformat(v.replace('Z', '+00:00'))
    need(t.tzinfo is not None, 'TIMEZONE_REQUIRED')
    return t


def prepare_admission(repo, policy_ref, policy_blob, expected_sha256, task, role, now):
    need(not any(k.startswith('GIT_') for k in os.environ), 'UNTRUSTED_GIT_ENV')
    need(git(repo, 'rev-parse', '--is-bare-repository').strip() == b'true', 'BARE_REQUIRED')
    need(now.tzinfo is not None, 'CLOCK')
    tip = direct(repo, policy_ref)
    raw = blob(repo, {'commit': tip, 'path': 'admission/research-policy.json', 'blob': policy_blob})
    need(hashlib.sha256(raw).hexdigest() == expected_sha256, 'UNTRUSTED_POLICY')
    p = decode(raw)
    need(p['schema'] == 'mads.research.admission.v1' and words(p['project']), 'POLICY_SCHEMA')
    issued, expires = instant(p['issued_at']), instant(p['expires_at'])
    need(issued <= now < expires and expires - issued <= dt.timedelta(minutes=15), 'POLICY_EXPIRED')
    need(p['stop'] is False and p['mode'] in ('NORMAL', 'INTAKE_ONLY'), 'STOP_OR_MODE')
    need(p['role'] == role and words(role) and p['lease_active'] is True and type(p['epoch']) is int and p['epoch'] > 0 and instant(p['lease_expires']) > now, 'LEASE_OR_ROLE')
    need(words(p['order']) and words(p['queue']), 'ORDER_QUEUE')
    need(type(p['guards']) is dict and len(p['guards']) >= 2 and policy_ref not in p['guards'] and p['source_ref'] not in p['guards'], 'GUARD_SET')
    need(policy_ref != p['source_ref'], 'OVERLAPPING_REFS')
    guards = {policy_ref: tip, p['source_ref']: p['head'], **p['guards']}
    for ref, expected in guards.items():
        need(oid(expected) and direct(repo, ref) == expected, 'REF_DRIFT')
    need(type(p['tasks']) is list, 'TASKS')
    tasks = {}
    for row in p['tasks']:
        need(words(row['id']) and row['id'] not in tasks, 'TASK_ID')
        tasks[row['id']] = row
    row = tasks[task]
    need(row['state'] == 'READY' and row['order'] == p['order'] and row['role'] == role, 'NOT_READY_OR_WRONG_ORDER')
    need(type(row['depends_on']) is list and task not in row['depends_on'] and all(dep in tasks and tasks[dep]['state'] == 'DONE' for dep in row['depends_on']), 'DEPENDENCY_BLOCKED')
    a = row['research']
    need(all(a[k] == v for k, v in {'task':task, 'head':p['head'], 'author':role, 'kind':row['kind'], 'risk':row['risk'], 'stop':p['stop'], 'mode':p['mode'], 'exception_task':p['exception_task'], 'locks':p['locks']}.items()), 'ANCHOR_BINDING')
    a_raw = json.dumps(a, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    status = verify(repo, a_raw, hashlib.sha256(a_raw).hexdigest(), task, p['head'], now.astimezone(dt.timezone.utc).date())
    need(status in ('READY_FOR_IMPLEMENTATION', 'NOT_APPLICABLE'), 'GATE_DENIED')
    identity = json.dumps([p['project'], p['order'], task, role, p['epoch'], p['head']], separators=(',', ':')).encode()
    receipt = PREFIX + hashlib.sha256(identity).hexdigest()
    return p, row, guards, tip, receipt, status


def admit(repo, policy_ref, policy_blob, expected_sha256, task, role, now):
    started = time.monotonic()
    p, _, guards, tip, receipt, status = prepare_admission(repo, policy_ref, policy_blob, expected_sha256, task, role, now)
    expires = instant(p['expires_at'])
    # CAS verifies all current refs in the same Git transaction as the unique receipt.
    # Canonical writer must prohibit symbolic refs, receipt deletion and raw bypass.
    commands = ['start'] + [f'verify {ref} {old}' for ref, old in sorted(guards.items())] + [f'create {receipt} {tip}', 'prepare', 'commit', '']
    current = now + dt.timedelta(seconds=time.monotonic() - started)
    need(current < expires and current < instant(p['lease_expires']), 'EXPIRED_BEFORE_TRANSACTION')
    subprocess.run(['git', '--no-replace-objects', '-C', str(repo), 'update-ref', '--no-deref', '--stdin'], input='\n'.join(commands).encode(), capture_output=True, check=True, timeout=15)
    need(git(repo, 'rev-parse', '--verify', receipt).decode().strip() == tip and all(direct(repo, ref) == old for ref, old in guards.items()), 'POSTCOMMIT_DRIFT')
    return {'status':'RESEARCH_ADMISSION_RECORDED', 'research':status, 'task':task, 'role':role, 'head':p['head'], 'policy':tip, 'receipt':receipt, 'source_write_authorized':False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, required=True)
    for name in ('policy-ref','policy-blob','expected-sha256','task','role'):
        p.add_argument('--'+name, required=True)
    a = p.parse_args()
    try:
        out = admit(a.repo, a.policy_ref, a.policy_blob, a.expected_sha256, a.task, a.role, dt.datetime.now(dt.timezone.utc))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError, subprocess.SubprocessError) as e:
        print(json.dumps({'status':'BLOCKED_RESEARCH','reason':str(e)})); return 2
    print(json.dumps(out, sort_keys=True)); return 0


if __name__ == '__main__':
    sys.exit(main())
