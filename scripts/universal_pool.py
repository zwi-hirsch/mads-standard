"""Neutral identity registry and read-only task assignment reference.
The protected adapter authenticates principals and enrollment, session, STOP,
scope and reviewer eligibility. Neither UUID nor registration grants access.
"""
import hashlib
import json
import os
import re
import subprocess
import uuid

PREFIX = 'refs/heads/mads-identities/'
HEX = re.compile(r'[0-9a-f]{64}\Z')
AGENT = re.compile(r'agent-[0-9a-f]{32}\Z')


def need(ok, code):
    if not ok:
        raise ValueError(code)


def git(repo, *args, data=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_NO_REPLACE_OBJECTS='1')
    return subprocess.run(['git', '--no-replace-objects', '-C', str(repo), *args],
                          input=data, capture_output=True, check=True, timeout=20, env=env).stdout


def ref(repo, name):
    rows = [r.split('\t') for r in git(repo, 'for-each-ref', '--format=%(refname)%09%(symref)%09%(objectname)', name).decode().splitlines() if r.split('\t')[0] == name]
    if not rows:
        return None
    need(len(rows) == 1 and not rows[0][1], 'SYMBOLIC_IDENTITY_REF')
    return rows[0][2]


def register(repo, principal_key, enrollment_allowed=False):
    """Principal key is a stable opaque adapter-provided 256-bit identifier.
    It is NOT accepted from an untrusted caller. Existing bindings recover
    identity only; session/epoch admission is a separate protected operation.
    """
    need(type(principal_key) is str and HEX.fullmatch(principal_key), 'PRINCIPAL_KEY')
    need(type(enrollment_allowed) is bool, 'ENROLLMENT_POLICY')
    need(git(repo, 'rev-parse', '--is-bare-repository').strip() == b'true', 'BARE_REQUIRED')
    key = hashlib.sha256(('mads-principal-v1:'+principal_key).encode()).hexdigest()
    pref = PREFIX+'principals/'+key
    def recover():
        tip = ref(repo, pref)
        if tip is None:
            return None
        record = json.loads(git(repo, 'show', tip+':identity.json'))
        aid = record.get('agent_id')
        need(type(aid) is str and AGENT.fullmatch(aid), 'REGISTRY_RECORD')
        need(record == {'schema':'mads.identity.v1','agent_id':aid,'principal_binding':key,'kind':'ENGINEERING','authority_granted':False}, 'REGISTRY_RECORD')
        need(ref(repo, PREFIX+'agents/'+aid)==tip, 'REGISTRY_INCONSISTENT')
        return dict(agent_id=aid, receipt=tip, recovered=True, authority_granted=False)
    old = recover()
    if old is not None:
        return old
    need(enrollment_allowed, 'ENROLLMENT_DENIED')
    aid = 'agent-'+uuid.uuid4().hex
    record = dict(schema='mads.identity.v1',agent_id=aid,principal_binding=key,kind='ENGINEERING',authority_granted=False)
    blob = git(repo,'hash-object','-w','--stdin',data=json.dumps(record,sort_keys=True).encode()+b'\n').decode().strip()
    tree = git(repo,'mktree',data=f'100644 blob {blob}\tidentity.json\n'.encode()).decode().strip()
    commit = git(repo,'commit-tree',tree,data=b'MADS neutral identity enrollment\n').decode().strip()
    try:
        git(repo,'update-ref','--no-deref','--stdin',data=f'start\ncreate {pref} {commit}\ncreate {PREFIX}agents/{aid} {commit}\nprepare\ncommit\n'.encode())
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        old = recover()
        if old is not None:
            return old
        raise ValueError('ENROLLMENT_RECONCILE_REQUIRED')
    out = recover()
    need(out is not None and out['receipt']==commit, 'ENROLLMENT_RECONCILE_REQUIRED')
    return dict(out,recovered=False)


def path(p):
    need(type(p) is str and p and not p.startswith('/') and '\\' not in p and all(x not in ('','.','..') for x in p.split('/')), 'PATH')
    return p.casefold().split('/')


def overlap(a,b):
    return any(x[:len(y)]==y or y[:len(x)]==x for x in a for y in b)


def plan(snapshot):
    """Read-only pull candidates. No permanent specialist/role on READY tasks.
    Trusted snapshot supplies eligibility and real capabilities, not self-claims.
    Actual claim remains atomic and separately authorized.
    """
    need(type(snapshot['stop']) is bool and snapshot['mode'] in ('NORMAL','INTAKE_ONLY'), 'POLICY')
    agents, tasks = snapshot['agents'], snapshot['tasks']
    need(type(agents) is dict and type(tasks) is list, 'SNAPSHOT')
    by_id = {}
    for t in tasks:
        need(type(t['id']) is str and t['id'] and t['id'] not in by_id, 'TASK_ID')
        need(t['state'] in ('READY','RUNNING','DONE','BLOCKED','RESULT_READY'), 'STATE')
        need(t['kind'] in ('DEVELOP','FIX','INTAKE','QA','INTEGRATE','RECOVERY','DOC','NATIVE','DEPLOY'), 'KIND')
        need(type(t['authorized']) is bool and type(t['priority']) is int, 'TASK_FIELDS')
        need(type(t['depends']) is list and type(t['eligible_agents']) is list and type(t['contributors']) is list and type(t['requires']) is list, 'TASK_LISTS')
        need(type(t['read']) is list and type(t['write']) is list and bool(t['read'] or t['write']), 'IMPACT')
        by_id[t['id']] = dict(t,r=[path(p) for p in t['read']],w=[path(p) for p in t['write']])
    for t in by_id.values():
        need(all(d in by_id for d in t['depends']), 'UNKNOWN_DEPENDENCY')
    busy = set()
    running = [t for t in by_id.values() if t['state']=='RUNNING']
    for t in running:
        need(t.get('assignee') in agents and t['assignee'] not in busy, 'RUNNING_ASSIGNMENT')
        busy.add(t['assignee'])
    chosen, blocked = [], {}
    for t in sorted(by_id.values(),key=lambda x:(-x['priority'],x['id'])):
        if t['state']!='READY':
            continue
        reason = None
        if snapshot['stop']: reason='STOP'
        elif not t['authorized']: reason='NO_AUTHORITY'
        elif t['kind']=='DEPLOY': reason='SEPARATE_DEPLOY_AUTHORITY'
        elif snapshot['mode']=='INTAKE_ONLY' and t['kind']=='DEVELOP': reason='INTAKE_ONLY'
        elif any(by_id[d]['state']!='DONE' for d in t['depends']): reason='DEPENDENCY'
        elif any(overlap(t['w'],x['r']+x['w']) or overlap(x['w'],t['r']) for x in running): reason='SCOPE_CONFLICT'
        if reason:
            blocked[t['id']]=reason
            continue
        candidates=[]
        for aid,a in sorted(agents.items()):
            need(a['kind'] in ('ENGINEERING','SERVER') and type(a['active']) is bool and type(a['capabilities']) is list, 'AGENT_FIELDS')
            if not a['active'] or aid in busy or aid not in t['eligible_agents'] or not set(t['requires'])<=set(a['capabilities']): continue
            if (t['kind']=='NATIVE') != (a['kind']=='SERVER'): continue
            if t['kind']=='QA' and (aid in t['contributors'] or a.get('independent_review_eligible',False) is not True): continue
            candidates.append(aid)
        if not candidates:
            blocked[t['id']]='NO_ELIGIBLE_IDLE_AGENT'
            continue
        aid=candidates[0]; busy.add(aid); running.append(t)
        chosen.append(dict(task=t['id'],agent_id=aid))
    return dict(suggested=chosen,blocked=blocked,authority_granted=False)
