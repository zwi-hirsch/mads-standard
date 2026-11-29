"""Build an immutable review train; never grant authority or update a ref.
Input grants and review identities MUST come from an authenticated project adapter.
This reference accepts exact-base, non-overlapping, independently reviewed submissions.
"""
import os
import re
import subprocess
import tempfile
from pathlib import Path

OID = re.compile(r'[0-9a-f]{40}\Z')
PATH = re.compile(r'[A-Za-z0-9_.@+/-]+\Z')
REGULAR = {'100644', '100755'}
ZERO = '0' * 40


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def git(repo, *args, data=None, index=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_NO_REPLACE_OBJECTS='1', GIT_TERMINAL_PROMPT='0')
    if index is not None:
        env['GIT_INDEX_FILE'] = str(index)
    return subprocess.run(['git', '--no-replace-objects', '-C', str(repo), *args],
                          input=data, capture_output=True, check=True, timeout=15, env=env).stdout


def literal(p):
    return (type(p) is str and PATH.fullmatch(p) and
            all(x not in ('', '.', '..', '.git') for x in p.casefold().split('/')) and
            p.casefold().split('/')[0] not in ('.github', '.gitea', 'admission', 'coordination', 'memory') and
            p.casefold() not in ('agents.md', 'multi-agent-development-system.md'))


def oid(value):
    return type(value) is str and OID.fullmatch(value)


def overlap(a, b):
    a, b = a.casefold().split('/'), b.casefold().split('/')
    return a[:len(b)] == b or b[:len(a)] == a


def assemble(repo, base, submissions):
    """Return exact candidate tree and parents; caller owns all policy and ref writes."""
    repo = Path(repo).resolve(strict=True)
    need(git(repo, 'rev-parse', '--is-bare-repository').strip() == b'true', 'BARE_REQUIRED')
    need(oid(base) and git(repo, 'cat-file', '-t', base).strip() == b'commit', 'BASE')
    need(type(submissions) is list and 0 < len(submissions) <= 32, 'BATCH_SIZE')
    seen, changes, parents = set(), {}, [base]
    for s in sorted(submissions, key=lambda x: x['id']):
        task, head, author, reviewer, allowed = (s[k] for k in ('id','head','author','reviewer','paths'))
        need(type(task) is str and task and task not in seen, 'DUPLICATE_TASK')
        seen.add(task)
        need(type(author) is str and bool(author) and type(reviewer) is str and bool(reviewer) and author != reviewer, 'INDEPENDENT_REVIEW_REQUIRED')
        need(s['reviewed_head'] == head and s['base'] == base, 'STALE_REVIEW_OR_BASE')
        need(oid(head) and head not in parents and git(repo, 'rev-list', '--parents', '-n', '1', head).decode().split() == [head, base], 'SUBMISSION_PARENT')
        need(type(allowed) is list and allowed and all(literal(p) for p in allowed) and len(set(allowed)) == len(allowed), 'SCOPE')
        raw = git(repo, 'diff-tree', '--no-commit-id', '--raw', '--no-abbrev', '-r', '-z', '--no-renames', base, head).split(b'\0')
        need(raw[-1] == b'' and len(raw) > 1 and len(raw) % 2 == 1, 'EMPTY_DIFF')
        for hdr, name in zip(raw[:-1:2], raw[1:-1:2]):
            oldmode, mode, old, new, status = hdr.decode('ascii').split()
            path = name.decode('utf-8')
            need(literal(path) and path in allowed, 'OUT_OF_SCOPE')
            need(oldmode[1:] in REGULAR | {'000000'} and mode in REGULAR | {'000000'} and status in ('A','M','D'), 'UNSAFE_MODE')
            need(not any(overlap(path, p) for p in changes), 'OVERLAPPING_SUBMISSIONS')
            changes[path] = (mode, new)
        parents.append(head)
    with tempfile.TemporaryDirectory() as tmp:
        index = Path(tmp) / 'index'
        git(repo, 'read-tree', base, index=index)
        records = b''.join(f'{mode} {sha}\t{p}\0'.encode() for p, (mode, sha) in sorted(changes.items()))
        git(repo, 'update-index', '-z', '--index-info', data=records, index=index)
        tree = git(repo, 'write-tree', index=index).decode().strip()
    return {'tree':tree, 'parents':parents, 'paths':sorted(changes),
            'status':'ASSEMBLED_NOT_ACCEPTED', 'authority_granted':False}
