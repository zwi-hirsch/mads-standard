#!/usr/bin/env python3
"""§35 reference canonical writer; trusted caller and protected Git required."""
import argparse
import datetime as dt
import json
import select
import subprocess
import sys
import time
from pathlib import Path

from mads_research_admission import prepare_admission, instant, PREFIX
from mads_research_gate import SAFE, git, need, oid

CONSUMED = 'refs/heads/mads-research-consumed/'


def literal(path):
    return type(path) is str and SAFE.fullmatch(path) and all(x not in ('.', '..', '.git') for x in path.split('/'))


def protected(path):
    return (path in ('AGENTS.md', 'MULTI-AGENT-DEVELOPMENT-SYSTEM.md') or
            path.split('/')[0] in ('.github', '.gitea', 'admission', 'coordination', 'memory'))


def scope(repo, base, candidate, allowed):
    need(oid(candidate) and git(repo, 'cat-file', '-t', candidate).strip() == b'commit', 'CANDIDATE_COMMIT')
    need(git(repo, 'rev-list', '--parents', '-n', '1', candidate).decode().split() == [candidate, base], 'CANDIDATE_PARENT')
    need(type(allowed) is list and bool(allowed) and all(literal(p) and not protected(p) for p in allowed) and len(set(allowed)) == len(allowed), 'WRITE_SCOPE')
    raw = git(repo, 'diff-tree', '--no-commit-id', '--raw', '--no-abbrev', '-r', '-z', '--no-renames', base, candidate)
    fields = raw.split(b'\0')
    need(fields[-1] == b'' and len(fields) > 1 and len(fields) % 2 == 1, 'EMPTY_OR_INVALID_DIFF')
    changed = []
    for header, path in zip(fields[0:-1:2], fields[1:-1:2]):
        old, new, _, _, status = header.decode('ascii').split()
        name = path.decode('utf-8')
        need(old in (':000000', ':100644', ':100755') and new in ('000000', '100644', '100755') and status in ('A', 'M', 'D'), 'UNSAFE_MODE_OR_STATUS')
        need(literal(name) and not protected(name) and name in allowed, 'OUT_OF_SCOPE:'+name)
        changed.append(name)
    return sorted(changed)


def receipt_tip(repo, ref):
    entries = git(repo, 'for-each-ref', '--format=%(refname)%09%(symref)%09%(objectname)', ref).decode().splitlines()
    matches = [x.split('\t') for x in entries if x.split('\t')[0] == ref]
    need(len(matches) == 1 and matches[0][1] == '' and oid(matches[0][2]), 'RECEIPT_MISSING_OR_SYMBOLIC')
    return matches[0][2]


def atomic_publish(repo, commands, expected, expires, started, now):
    # POSIX reference: lock all guarded refs, then verify directness and time
    # before committing. Privileged raw ref mutation is outside this boundary.
    argv = ['git', '--no-replace-objects', '-C', str(repo), 'update-ref', '--no-deref', '--stdin']
    with subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, bufsize=0) as proc:
        try:
            def step(data, reply):
                proc.stdin.write(data.encode()); proc.stdin.flush()
                need(bool(select.select([proc.stdout], [], [], 5)[0]), 'TRANSACTION_TIMEOUT')
                need(proc.stdout.readline() == reply, 'TRANSACTION_REF_CONFLICT')
            step('start\n', b'start: ok\n')
            step('\n'.join(commands[1:-2])+'\n', b'prepare: ok\n')
            for ref, old in expected.items():
                need(receipt_tip(repo, ref) == old, 'PREPARED_REF_DRIFT')
            need(now + dt.timedelta(seconds=time.monotonic() - started) < expires, 'EXPIRED_WHILE_PREPARED')
            step('commit\n', b'commit: ok\n')
            proc.stdin.close()
            need(proc.wait(timeout=5) == 0, 'TRANSACTION_FAILED')
        finally:
            if proc.poll() is None:
                proc.kill(); proc.wait(timeout=5)


def publish(repo, policy_ref, policy_blob, expected_sha256, task, role, candidate, now):
    started = time.monotonic()
    p, row, guards, tip, receipt, status = prepare_admission(repo, policy_ref, policy_blob, expected_sha256, task, role, now)
    source = p['source_ref']
    need(source.startswith(('refs/heads/agent/', 'refs/heads/owner/')), 'PROTECTED_SOURCE_REF')
    need(not any(ref.startswith(CONSUMED) for ref in guards), 'RESERVED_GUARD')
    need(receipt_tip(repo, receipt) == tip, 'RECEIPT_POLICY_DRIFT')
    changed = scope(repo, p['head'], candidate, row['write_paths'])
    consumed = CONSUMED + receipt.removeprefix(PREFIX)
    # Only the protected writer can update source/receipt refs. The authenticated
    # caller supplies candidate and current policy digest; Git CAS is not identity.
    commands = ['start'] + [f'verify {ref} {old}' for ref, old in sorted(guards.items()) if ref != source]
    commands += [f'verify {receipt} {tip}', f'update {source} {candidate} {p["head"]}', f'create {consumed} {candidate}', 'prepare', 'commit', '']
    current = now + dt.timedelta(seconds=time.monotonic() - started)
    need(current < instant(p['expires_at']) and current < instant(p['lease_expires']), 'EXPIRED_BEFORE_WRITE')
    atomic_publish(repo, commands, {**guards, receipt:tip}, min(instant(p['expires_at']), instant(p['lease_expires'])), started, now)
    need(receipt_tip(repo, consumed) == candidate and receipt_tip(repo, source) == candidate, 'AMBIGUOUS_POSTCOMMIT')
    return {'status':'SOURCE_PUBLISHED', 'task':task, 'role':role, 'base':p['head'], 'head':candidate, 'research':status, 'receipt':receipt, 'consumed':consumed, 'changed':changed}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, required=True)
    for name in ('policy-ref','policy-blob','expected-sha256','task','role','candidate'):
        p.add_argument('--'+name, required=True)
    a = p.parse_args()
    try:
        out = publish(a.repo, a.policy_ref, a.policy_blob, a.expected_sha256, a.task, a.role, a.candidate, dt.datetime.now(dt.timezone.utc))
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError, subprocess.SubprocessError) as e:
        print(json.dumps({'status':'BLOCKED_RESEARCH_WRITE','reason':str(e)})); return 2
    print(json.dumps(out, sort_keys=True)); return 0


if __name__ == '__main__':
    sys.exit(main())
