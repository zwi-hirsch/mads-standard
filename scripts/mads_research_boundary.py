#!/usr/bin/env python3
"""Isolated canonical Git boundary: deny network pushes, import bundle objects only.

Never install on an existing production repository without an explicit migration.
The canonical repository, launcher, hook and digest must be outside agent control.
"""
import hashlib
import os
import subprocess
import tempfile
from pathlib import Path

from mads_research_gate import git, need, oid

HOOK = b'#!/bin/sh\nprintf "%s\\n" "MADS: canonical receive denied; submit to staging" >&2\nexit 1\n'
SUBMISSION = 'refs/heads/submission'
MAX_BUNDLE = 64 * 1024 * 1024


def verify_boundary(repo):
    """Check static local prerequisites, not OS/account/remote enforcement."""
    need(not any(k.startswith('GIT_') for k in os.environ), 'UNTRUSTED_GIT_ENV')
    repo = Path(repo).resolve(strict=True)
    need(git(repo, 'rev-parse', '--is-bare-repository').strip() == b'true', 'BARE_REQUIRED')
    need(Path(git(repo, 'rev-parse', '--absolute-git-dir').decode().strip()) == repo, 'REPO_DRIFT')
    cfg = subprocess.run(['git', '-C', str(repo), 'config', '--get-all', 'core.hooksPath'], capture_output=True, check=False, timeout=5)
    need(cfg.returncode == 1 and not cfg.stdout, 'HOOK_PATH_OVERRIDE')
    hook = repo / 'hooks' / 'pre-receive'
    need(not hook.is_symlink() and hook.is_file() and hook.read_bytes() == HOOK and os.access(hook, os.X_OK), 'CANONICAL_HOOK_MISSING_OR_DRIFT')
    return repo


def import_bundle(repo, bundle, expected_sha256, candidate):
    """Import only objects from an independently pinned, immutable submission.

    No canonical ref, admission, source permission or candidate approval is issued.
    Caller must authenticate actor, candidate and digest outside agent control.
    """
    repo = verify_boundary(repo)
    need(oid(candidate), 'CANDIDATE_OID')
    with Path(bundle).open('rb') as stream:
        raw = stream.read(MAX_BUNDLE + 1)
    need(0 < len(raw) <= MAX_BUNDLE, 'BUNDLE_SIZE')
    need(hashlib.sha256(raw).hexdigest() == expected_sha256, 'BUNDLE_DIGEST')
    with tempfile.TemporaryDirectory() as tmp:
        frozen = Path(tmp) / 'candidate.bundle'
        frozen.write_bytes(raw)
        heads = git(repo, 'bundle', 'list-heads', str(frozen)).decode().splitlines()
        need(heads == [candidate + ' ' + SUBMISSION], 'SUBMISSION_HEADS')
        git(repo, 'bundle', 'verify', str(frozen))
        before = git(repo, 'for-each-ref', '--format=%(refname)%09%(objectname)')
        git(repo, '-c', 'fetch.fsckObjects=true', 'fetch', '--no-tags', '--no-write-fetch-head', '--refmap=', '--no-auto-maintenance', '--no-write-commit-graph', str(frozen), SUBMISSION)
        need(git(repo, 'for-each-ref', '--format=%(refname)%09%(objectname)') == before, 'REF_DRIFT_DURING_IMPORT')
        need(git(repo, 'cat-file', '-t', candidate).strip() == b'commit', 'CANDIDATE_NOT_COMMIT')
    return {'status':'CANDIDATE_OBJECTS_IMPORTED', 'candidate':candidate, 'source_write_authorized':False}
