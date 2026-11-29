"""Read-only reference planner for MADS parallel lanes, not an admission authority."""
from pathlib import PurePosixPath

KINDS = {'DEVELOP', 'INTAKE', 'INTEGRATE', 'QA', 'NATIVE', 'DEPLOY', 'FIX', 'RECOVERY'}
STATES = {'READY', 'RUNNING', 'DONE', 'BLOCKED', 'RESULT_READY'}
SERVER = {'NATIVE', 'DEPLOY', 'FIX'}
INTAKE = {'INTAKE', 'INTEGRATE', 'QA', 'NATIVE', 'FIX', 'RECOVERY'}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def path(p):
    require(type(p) is str and p and not p.startswith('/') and '\\' not in p and all(x not in ('', '.', '..') for x in p.split('/')), 'INVALID_PATH')
    return PurePosixPath(p.casefold()).parts


def intersects(a, b):
    return any(x[:len(y)] == y or y[:len(x)] == x for x in a for y in b)


def conflicts(a, b):
    return (intersects(a['_w'], b['_w'] + b['_r']) or
            intersects(b['_w'], a['_r']))


def plan(snapshot):
    require(type(snapshot['stop']) is bool and snapshot['mode'] in ('NORMAL', 'INTAKE_ONLY'), 'POLICY')
    roles = snapshot['roles']
    require(type(roles) is dict, 'ROLES')
    tasks = {}
    for raw in snapshot['tasks']:
        t = dict(raw)
        require(type(t['id']) is str and t['id'] and t['id'] not in tasks, 'TASK_ID')
        require(t['role'] in roles and t['kind'] in KINDS and t['state'] in STATES, 'TASK')
        require(type(t['authorized']) is bool and type(t['priority']) is int and type(t['age']) is int and t['age'] >= 0, 'TASK_FIELDS')
        require(type(t['depends']) is list and len(t['depends']) == len(set(t['depends'])), 'DEPENDENCIES')
        require(type(t['read']) is list and type(t['write']) is list, 'PATHS')
        t['_r'], t['_w'] = [path(p) for p in t['read']], [path(p) for p in t['write']]
        require(t['_r'] or t['_w'], 'UNKNOWN_IMPACT')
        tasks[t['id']] = t
    # Reject unknown dependencies and cycles before selection.
    visiting, visited = set(), set()
    def visit(i):
        require(i in tasks and i not in visiting, 'DEPENDENCY_CYCLE_OR_UNKNOWN')
        if i in visited:
            return
        visiting.add(i)
        for d in tasks[i]['depends']:
            visit(d)
        visiting.remove(i); visited.add(i)
    for i in tasks:
        visit(i)
    running = [t for t in tasks.values() if t['state'] == 'RUNNING']
    pending = sorted([t for t in tasks.values() if t['state'] == 'RESULT_READY'], key=lambda t: (-t['age'], t['id']))
    selected, blocked = [], {}
    for t in sorted(tasks.values(), key=lambda t: (t['kind'] not in INTAKE, -t['priority'], -t['age'], t['id'])):
        if t['state'] != 'READY':
            continue
        r = roles[t['role']]
        require(r['kind'] in ('ENGINEERING','SERVER') and type(r['active']) is bool, 'ROLE_POLICY')
        reason = None
        if snapshot['stop']: reason = 'STOP'
        elif not t['authorized']: reason = 'NO_AUTHORITY'
        elif not r['active']: reason = 'ROLE_INACTIVE'
        elif r['kind'] == 'SERVER' and t['kind'] not in SERVER: reason = 'SERVER_NOT_DEVELOPER'
        elif t['kind'] == 'DEPLOY': reason = 'DEPLOY_REQUIRES_SEPARATE_AUTHORITY'
        elif snapshot['mode'] == 'INTAKE_ONLY' and t['kind'] not in INTAKE: reason = 'INTAKE_ONLY'
        elif any(tasks[d]['state'] != 'DONE' for d in t['depends']): reason = 'DEPENDENCY'
        elif any(x['role'] == t['role'] for x in running + selected): reason = 'ROLE_BUSY'
        elif any(conflicts(t, x) for x in running + selected): reason = 'SCOPE_CONFLICT'
        elif t['kind'] == 'DEVELOP' and any(conflicts(t, x) for x in pending): reason = 'PENDING_RESULT'
        if reason:
            blocked[t['id']] = reason
        else:
            selected.append(t)
    return {'suggested': [t['id'] for t in selected], 'blocked': blocked,
            'result_intake': [t['id'] for t in pending], 'authority_granted': False}
