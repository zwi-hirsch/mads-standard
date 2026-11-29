import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import test_mads_research_writer as writer
import test_mads_research_admission as fixtures
from mads_research_boundary import HOOK, import_bundle, verify_boundary


class BoundaryTests(unittest.TestCase):
    setUp = fixtures.AdmissionTests.setUp
    g = fixtures.AdmissionTests.g
    publish = fixtures.AdmissionTests.publish
    setup_policy = fixtures.AdmissionTests.setup_policy
    run_gate = fixtures.AdmissionTests.run_gate
    configure = writer.WriterTests.configure
    run_write = writer.WriterTests.run_write

    def prepare(self):
        self.configure()
        self.hook = self.repo / 'hooks' / 'pre-receive'
        self.hook.write_bytes(HOOK); self.hook.chmod(0o755)
        self.client = Path(self.tmp.name) / 'client'
        self.cmd('git','clone','-q','--no-local','--branch','agent/dev',str(self.repo),str(self.client))
        self.cmd('git','-C',str(self.client),'config','user.name','Agent Fixture')
        self.cmd('git','-C',str(self.client),'config','user.email','agent@example.invalid')
        (self.client/'feature.py').write_text('new code\n')
        self.cmd('git','-C',str(self.client),'add','feature.py')
        self.cmd('git','-C',str(self.client),'commit','-qm','candidate')
        self.candidate = self.cmd('git','-C',str(self.client),'rev-parse','HEAD').stdout.decode().strip()
        self.cmd('git','-C',str(self.client),'branch','submission')
        self.bundle = Path(self.tmp.name)/'candidate.bundle'
        self.cmd('git','-C',str(self.client),'bundle','create',str(self.bundle),'refs/heads/submission','^'+self.head)
        self.bundle_digest = hashlib.sha256(self.bundle.read_bytes()).hexdigest()

    def cmd(self,*args,check=True,**kw):
        return subprocess.run(args,capture_output=True,check=check,timeout=15,**kw)

    def test_canonical_push_denied(self):
        self.prepare()
        p = self.cmd('git','-C',str(self.client),'push','origin','HEAD:refs/heads/agent/dev',check=False)
        self.assertNotEqual(p.returncode,0); self.assertIn(b'canonical receive denied',p.stderr)
        self.assertEqual(self.g('rev-parse',self.source),self.head)

    def test_multi_ref_push_denied(self):
        self.prepare()
        p = self.cmd('git','-C',str(self.client),'push','--atomic','origin','HEAD:refs/heads/agent/dev','HEAD:refs/tags/bypass',check=False)
        self.assertNotEqual(p.returncode,0); self.assertIn(b'canonical receive denied',p.stderr)
        self.assertEqual(self.g('rev-parse',self.source),self.head)
        self.assertEqual(self.g('for-each-ref','refs/tags/bypass'),'')

    def test_import_then_writer(self):
        self.prepare()
        p=self.cmd('git','--git-dir',str(self.repo),'cat-file','-t',self.candidate,check=False); self.assertNotEqual(p.returncode,0)
        out=import_bundle(self.repo,self.bundle,self.bundle_digest,self.candidate)
        self.assertFalse(out['source_write_authorized']); self.assertEqual(self.g('rev-parse',self.source),self.head)
        self.assertFalse((self.repo/'FETCH_HEAD').exists())
        self.assertEqual(self.run_write(self.candidate)['head'],self.candidate)
        self.assertEqual(self.g('rev-parse',self.source),self.candidate)

    def test_bundle_digest(self):
        self.prepare()
        with self.assertRaisesRegex(ValueError,'BUNDLE_DIGEST'): import_bundle(self.repo,self.bundle,'0'*64,self.candidate)
        self.assertEqual(self.g('rev-parse',self.source),self.head)

    def test_wrong_candidate(self):
        self.prepare()
        with self.assertRaisesRegex(ValueError,'SUBMISSION_HEADS'): import_bundle(self.repo,self.bundle,self.bundle_digest,self.head)

    def test_extra_bundle_ref(self):
        self.prepare(); self.bundle.unlink()
        self.cmd('git','-C',str(self.client),'bundle','create',str(self.bundle),'refs/heads/submission','refs/heads/agent/dev','^'+self.head)
        with self.assertRaisesRegex(ValueError,'SUBMISSION_HEADS'): import_bundle(self.repo,self.bundle,hashlib.sha256(self.bundle.read_bytes()).hexdigest(),self.candidate)

    def test_hook_drift(self):
        self.prepare(); self.hook.write_text('#!/bin/sh\nexit 0\n')
        with self.assertRaisesRegex(ValueError,'CANONICAL_HOOK'): verify_boundary(self.repo)

    def test_hook_override(self):
        self.prepare(); self.g('config','core.hooksPath','/tmp')
        with self.assertRaisesRegex(ValueError,'HOOK_PATH_OVERRIDE'): verify_boundary(self.repo)

    @unittest.skipUnless(hasattr(os,'geteuid') and os.geteuid()==0,'requires isolated root test process for uid separation')
    def test_unprivileged_direct_write_denied(self):
        self.prepare()
        # All paths are synthetic temp fixtures; do not alter real accounts or repos.
        Path(self.tmp.name).chmod(0o755)
        env=dict(os.environ,HOME='/tmp',GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1')
        run=lambda *a: self.cmd(*a,check=False,user=65534,group=65534,extra_groups=[],env=env)
        p=run('git','-c','safe.directory='+str(self.repo),'--git-dir',str(self.repo),'update-ref','refs/heads/bypass',self.head)
        self.assertNotEqual(p.returncode,0); self.assertIn(b'Permission denied',p.stderr)
        self.assertEqual(self.g('for-each-ref','refs/heads/bypass'),'')
        p=run('sh','-c','printf x >> "$1"','sh',str(self.hook)); self.assertNotEqual(p.returncode,0)
        p=run('sh','-c','printf x >> "$1"','sh',str(self.repo/'config')); self.assertNotEqual(p.returncode,0)
        self.assertEqual(self.hook.read_bytes(),HOOK)

    def test_raw_same_uid_bypass_is_not_prevented_by_hook(self):
        self.prepare()
        self.g('update-ref','refs/heads/bypass',self.head)
        self.assertEqual(self.g('rev-parse','refs/heads/bypass'),self.head)
        # Explicit limitation: hook alone cannot prevent direct writes by its owner.


if __name__ == '__main__': unittest.main()
