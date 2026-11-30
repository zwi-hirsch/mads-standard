#!/usr/bin/env python3
"""Reference §35 gate. Run only in a trusted, isolated verifier context."""
import argparse
import datetime as dt
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

OID = re.compile(r'[0-9a-f]{40}\Z')
HEX = re.compile(r'[0-9a-f]{64}\Z')
SAFE = re.compile(r'[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\Z')


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def words(v):
    return type(v) is str and bool(v.strip())


def oid(v):
    return type(v) is str and OID.fullmatch(v) is not None


def decode(raw):
    def pairs(items):
        out = {}
        for k, v in items:
            need(k not in out, 'DUPLICATE_KEY')
            out[k] = v
        return out
    def reject(_):
        raise ValueError('NONFINITE_JSON')
    data = json.loads(raw, object_pairs_hook=pairs, parse_constant=reject)
    need(type(data) is dict, 'OBJECT_REQUIRED')
    return data


def git(repo, *args):
    return subprocess.check_output(['git', '--no-replace-objects', '-C', str(repo), *args], stderr=subprocess.DEVNULL, timeout=15)


def blob(repo, pin):
    c, p, b = (pin[k] for k in ('commit', 'path', 'blob'))
    need(oid(c) and oid(b) and type(p) is str and SAFE.fullmatch(p) and all(x not in ('.', '..') for x in p.split('/')), 'INVALID_PIN')
    need(git(repo, 'cat-file', '-t', c).strip() == b'commit', 'NOT_COMMIT')
    entry = git(repo, 'ls-tree', '-z', c, '--', p)
    need(entry == ('100644 blob '+b+'\t'+p+'\0').encode(), 'BLOB_DRIFT_OR_UNSAFE_MODE')
    raw = git(repo, 'cat-file', 'blob', b)
    need(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() == b, 'BLOB_HASH')
    return raw


def verify(repo, anchor_raw, expected_digest, task, head, today):
    need(type(expected_digest) is str and HEX.fullmatch(expected_digest) and hashlib.sha256(anchor_raw).hexdigest() == expected_digest, 'UNTRUSTED_ANCHOR')
    a = decode(anchor_raw)
    need(a['schema'] == 'mads.research.anchor.v1' and a['task'] == task and words(task), 'TASK_DRIFT')
    need(oid(head) and a['head'] == head and git(repo, 'cat-file', '-t', head).strip() == b'commit', 'HEAD_DRIFT')
    need(oid(a['tree']) and git(repo, 'rev-parse', head+'^{tree}').decode().strip() == a['tree'], 'TREE_DRIFT')
    need(a['stop'] is False and a['mode'] in ('NORMAL', 'INTAKE_ONLY'), 'STOP_OR_MODE')
    need(a['mode'] == 'NORMAL' or a['exception_task'] == task, 'INTAKE_ONLY')
    need(a['kind'] in ('FEATURE', 'NARROW_FIX', 'RECOVERY', 'APPROVED_IMPLEMENTATION'), 'KIND')
    need(a['risk'] in ('NORMAL', 'HIGH') and words(a['author']), 'RISK_OR_AUTHOR')
    need(type(a['reviewers']) is list and all(words(v) for v in a['reviewers']), 'REVIEWERS')
    need(type(a['locks']) is dict, 'LOCK_MAP')
    for path, b in a['locks'].items():
        blob(repo, {'commit': head, 'path': path, 'blob': b})
    review = decode(blob(repo, a['review']))
    for key in ('task', 'head', 'tree', 'kind', 'risk', 'author'):
        need(review[key] == a[key], 'REVIEW_BINDING:'+key)
    need(review['schema'] == 'mads.research.review.v1' and review['reviewer'] in a['reviewers'] and review['reviewer'] != a['author'] and words(review['reason']), 'REVIEW_AUTHORITY')
    need(type(a['max_age_days']) is int and 0 < a['max_age_days'] <= 365, 'AGE_POLICY')
    def fresh(value):
        age = (today - dt.date.fromisoformat(value)).days
        need(0 <= age <= a['max_age_days'], 'STALE_OR_FUTURE')
    fresh(review['date'])
    if a['kind'] in ('NARROW_FIX', 'RECOVERY'):
        need(review['verdict'] == 'NOT_APPLICABLE' and review['record'] is None and a['record'] is None and a['risk'] == 'NORMAL', 'INVALID_EXCEPTION')
        return 'NOT_APPLICABLE'
    need(review['verdict'] == 'APPROVED' and review['record'] == a['record'], 'UNREVIEWED_RECORD')
    r = decode(blob(repo, a['record']))
    need(r['schema'] == 'mads.research.record.v1' and all(r[k] == a[k] for k in ('task', 'head', 'tree', 'author', 'risk')) and r['locks'] == a['locks'], 'RECORD_BINDING')
    fresh(r['date']); need(r['date'] <= review['date'], 'REVIEW_BEFORE_RESEARCH')
    for key in ('requirements', 'acceptance', 'constraints', 'reuse', 'rationale', 'dependency_plan', 'validation'):
        need(words(r[key]), 'MISSING_FIELD:'+key)
    need(type(r['sources']) is list and len(r['sources']) >= 2, 'SOURCES')
    urls = set()
    for s in r['sources']:
        u = urlsplit(s['url'])
        need(u.scheme == 'https' and u.hostname and not u.username and not u.password and words(s['revision']) and words(s['finding']), 'SOURCE_FORMAT')
        fresh(s['date']); need(s['date'] <= r['date'], 'SOURCE_AFTER_RECORD'); urls.add(s['url'])
    need(len(urls) >= 2, 'DUPLICATE_SOURCES')
    need(type(r['alternatives']) is list and len(r['alternatives']) >= 1, 'ALTERNATIVES')
    ids = set()
    for alt in r['alternatives']:
        need(words(alt['id']) and alt['id'] not in ids and words(alt['assessment']), 'ALTERNATIVE_FORMAT'); ids.add(alt['id'])
    need(r['selected'] in ids and (len(ids) >= 2 or words(r.get('single_reason'))), 'SELECTION')
    if a['risk'] == 'HIGH':
        need(review['independent_reviewer'] in a['reviewers'] and review['independent_reviewer'] not in (a['author'], review['reviewer']) and review['validation_verdict'] == 'PASS' and words(r['validation']), 'HIGH_RISK_REVIEW')
    return 'READY_FOR_IMPLEMENTATION'


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', type=Path, required=True)
    p.add_argument('--anchor', type=Path, required=True)
    p.add_argument('--expected-anchor-sha256', required=True)
    p.add_argument('--task', required=True)
    p.add_argument('--head', required=True)
    a = p.parse_args()
    try:
        result = verify(a.repo, a.anchor.read_bytes(), a.expected_anchor_sha256, a.task, a.head, dt.datetime.now(dt.timezone.utc).date())
    except (ValueError, KeyError, TypeError, OSError, AttributeError, subprocess.SubprocessError, OverflowError) as e:
        print(json.dumps({'status': 'BLOCKED_RESEARCH', 'reason': str(e)})); return 2
    print(json.dumps({'status': result, 'task': a.task, 'head': a.head, 'trusted_adapter_required': True})); return 0


if __name__ == '__main__':
    sys.exit(main())
