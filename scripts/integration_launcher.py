"""Local Linux intake-only staging entry point for an existing protected launcher.

Caller sends only a train ID over an accepted AF_UNIX stream connection. The
service owns the config, code, Git repository and trusted state projection.
Not a remote GitHub/Gitea adapter or identity enrollment service.
"""
import json
import os
import re
import socket
import stat
import struct
import time
from pathlib import Path

from integration_stage import canonical, direct, read_json, stage, unique, reject_constant, need, POLICY_PATH


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique, parse_constant=reject_constant)


def protected_parents(path):
    # The service must own the enclosing directory chain; permit root sticky /tmp.
    for parent in path.parents:
        s = parent.lstat()
        need(stat.S_ISDIR(s.st_mode) and s.st_uid in (0, os.geteuid()) and
             (not s.st_mode & 0o022 or (s.st_uid == 0 and s.st_mode & stat.S_ISVTX)), 'PARENT_UNSAFE')


def protected_config(path):
    path = Path(path)
    need(path.is_absolute(), 'ABSOLUTE_CONFIG_REQUIRED')
    protected_parents(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        s = os.fstat(f.fileno())
        need(stat.S_ISREG(s.st_mode) and s.st_uid == os.geteuid() and not s.st_mode & 0o077 and s.st_size <= 1048576, 'CONFIG_UNSAFE')
        raw = f.read(1048577)
    need(len(raw) <= 1048576, 'CONFIG_SIZE')
    cfg = decode(raw)
    need(cfg['schema'] == 'mads.integration.launcher.v1', 'CONFIG_SCHEMA')
    return cfg


def handle(conn, config_path):
    """Return/send a single result. Caller never selects identity, clock or pins."""
    try:
        need(conn.family == socket.AF_UNIX and conn.type == socket.SOCK_STREAM, 'LOCAL_STREAM_REQUIRED')
        _, uid, _ = struct.unpack('3i', conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i')))
        cfg = protected_config(config_path)
        actor = cfg['principals'].get(str(uid))
        need(uid != os.geteuid() and type(actor) is str and actor, 'UNENROLLED_PEER')
        raw = b''
        deadline = time.monotonic() + 3
        while not raw.endswith(b'\n'):
            remaining = deadline - time.monotonic()
            need(remaining > 0 and len(raw) < 1024, 'REQUEST_LIMIT')
            conn.settimeout(remaining)
            chunk = conn.recv(1024-len(raw))
            need(bool(chunk), 'INCOMPLETE_REQUEST')
            raw += chunk
        request = decode(raw)
        need(type(request) is dict and set(request) == {'train_id'} and type(request['train_id']) is str and re.fullmatch(r'[A-Za-z0-9_-]{1,80}', request['train_id']), 'REQUEST_SCHEMA')
        t = cfg['trains'].get(request['train_id'])
        need(type(t) is dict and t['integrator'] == actor, 'TRAIN_AUTHORITY')
        repo = Path(cfg['repo'])
        need(repo.is_absolute() and repo.resolve(strict=True) == repo, 'REPO_PATH')
        protected_parents(repo)
        need(not repo.stat().st_mode & 0o077, 'REPO_NOT_PRIVATE')
        for item in (repo, repo/'objects', repo/'refs', repo/'config'):
            s = item.lstat()
            need(not stat.S_ISLNK(s.st_mode) and s.st_uid == os.geteuid() and not s.st_mode & 0o022, 'REPO_UNSAFE')
        policy = read_json(repo, t['policy_commit'], POLICY_PATH, t['policy_digest'])
        need(policy['project'] == cfg['project'] and policy['train_id'] == request['train_id'] and policy['mode'] == 'INTAKE_ONLY', 'PROJECT_OR_MODE')
        stop_ref, claim_ref = cfg['stop_ref'], cfg['claim_ref']
        need(stop_ref != claim_ref and stop_ref in policy['guards'] and claim_ref in policy['guards'], 'STATE_GUARDS')
        stop_tip, claim_tip = direct(repo, stop_ref), direct(repo, claim_ref)
        need(policy['guards'][stop_ref] == stop_tip and policy['guards'][claim_ref] == claim_tip, 'STATE_DRIFT')
        stop = read_json(repo, stop_tip, 'mads/stop.json')
        need(stop == dict(schema='mads.stop.v1', project=cfg['project'], stop=False, mode='INTAKE_ONLY'), 'STOP_OR_MODE')
        claims = read_json(repo, claim_tip, 'mads/claims.json')
        need(claims['schema'] == 'mads.claims.v1' and claims['project'] == cfg['project'], 'CLAIMS_SCHEMA')
        for row in policy['submissions']:
            claim = claims['tasks'].get(row['id'])
            need(type(claim) is dict and claim['state'] == 'REVIEWED' and all(claim[k] == row[k] for k in ('author','head','base','paths','kind','review_commit')), 'CLAIM_MISMATCH')
            need(type(claim['epoch']) is int and claim['epoch'] > 0 and type(claim['session']) is str and claim['session'], 'CLAIM_SESSION')
        result = stage(repo, t['policy_ref'], t['policy_commit'], t['policy_digest'],
                       sorted(set(cfg['required_guards']) | {stop_ref, claim_ref}), actor)
    except Exception as exc:
        # Do not disclose protected config or raw Git stderr to the peer.
        reason = str(exc)
        reconcile = reason.startswith('RECONCILE_REQUIRED:')
        code = reason if isinstance(exc, ValueError) and re.fullmatch(r'[A-Z_]{1,80}', reason) else 'PREFLIGHT_OR_TRANSACTION_FAILED'
        result = {'status': 'RECONCILE_REQUIRED' if reconcile else 'BLOCKED',
                  'reason': 'RECONCILE_BY_TRAIN_ID' if reconcile else code, 'authority_granted': False}
    try:
        conn.settimeout(3)
        conn.sendall(canonical(result)+b'\n')
    except OSError:
        pass  # Immutable staging receipt remains authoritative; reconcile by train ID.
    return result
