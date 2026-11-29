import subprocess
import unittest
from unittest.mock import patch

import test_mads_research_admission as fixtures
from mads_research_writer import publish, CONSUMED, atomic_publish


class WriterTests(unittest.TestCase):
    # Reuse only the real bare Git fixture, not the inherited test cases.
    setUp = fixtures.AdmissionTests.setUp
    g = fixtures.AdmissionTests.g
    publish = fixtures.AdmissionTests.publish
    setup_policy = fixtures.AdmissionTests.setup_policy
    run_gate = fixtures.AdmissionTests.run_gate

    def configure(self, admit=True):
        self.source = 'refs/heads/agent/dev'
        self.g('update-ref',self.source,self.head)
        self.p['source_ref']=self.source
        self.row['write_paths']=['feature.py']
        self.setup_policy()
        if admit: self.run_gate()

    def candidate(self,path='feature.py',mode='100644',parent=None):
        b=self.g('hash-object','-w','--stdin',data=b'new code\n')
        tree=self.g('mktree',data=f'{mode} blob {b}\t{path}\n'.encode())
        return self.g('commit-tree',tree,'-p',parent or self.head,'-m','candidate')

    def run_write(self,candidate):
        return publish(self.repo,self.policy,self.b,self.digest,'F1','dev',candidate,self.now)

    def unchanged(self):
        self.assertEqual(self.g('rev-parse',self.source),self.head)
        self.assertEqual(self.g('for-each-ref',CONSUMED),'')

    def test_publish_and_consume(self):
        self.configure(); c=self.candidate(); out=self.run_write(c)
        self.assertEqual(out['status'],'SOURCE_PUBLISHED'); self.assertEqual(out['changed'],['feature.py'])
        self.assertEqual(self.g('rev-parse',self.source),c); self.assertEqual(self.g('rev-parse',out['consumed']),c)
        with self.assertRaisesRegex(ValueError,'REF_DRIFT'): self.run_write(c)
    def test_no_receipt(self):
        self.configure(False)
        with self.assertRaisesRegex(ValueError,'RECEIPT_MISSING'): self.run_write(self.candidate())
        self.unchanged()
    def test_wrong_path(self):
        self.configure()
        with self.assertRaisesRegex(ValueError,'OUT_OF_SCOPE'): self.run_write(self.candidate('other.py'))
        self.unchanged()
    def test_symlink(self):
        self.configure()
        with self.assertRaisesRegex(ValueError,'UNSAFE_MODE'): self.run_write(self.candidate(mode='120000'))
        self.unchanged()
    def test_wrong_parent(self):
        self.configure(); c=self.candidate(); d=self.candidate(parent=c)
        with self.assertRaisesRegex(ValueError,'CANDIDATE_PARENT'): self.run_write(d)
        self.unchanged()
    def test_empty(self):
        self.configure(); c=self.g('commit-tree',self.tree,'-p',self.head,'-m','empty')
        with self.assertRaisesRegex(ValueError,'EMPTY'): self.run_write(c)
        self.unchanged()
    def test_protected_scope(self):
        self.source='refs/heads/agent/dev'; self.g('update-ref',self.source,self.head); self.p['source_ref']=self.source
        self.row['write_paths']=['AGENTS.md']; self.setup_policy(); self.run_gate()
        with self.assertRaisesRegex(ValueError,'WRITE_SCOPE'): self.run_write(self.candidate('AGENTS.md'))
        self.unchanged()
    def test_protected_ref(self):
        self.row['write_paths']=['feature.py']; self.setup_policy(); self.run_gate()
        with self.assertRaisesRegex(ValueError,'PROTECTED_SOURCE_REF'): self.run_write(self.candidate())
        self.unchanged()
    def test_stop_race(self):
        self.configure(); c=self.candidate()
        def race(*args,**kwargs):
            self.g('update-ref','refs/heads/stop',c)
            return atomic_publish(*args,**kwargs)
        with patch('mads_research_writer.atomic_publish',side_effect=race):
            with self.assertRaisesRegex(ValueError,'TRANSACTION_REF_CONFLICT'): self.run_write(c)
        self.unchanged()
    def test_symbolic_race(self):
        self.configure(); c=self.candidate()
        def race(*args,**kwargs):
            self.g('symbolic-ref','refs/heads/stop','refs/heads/lease')
            return atomic_publish(*args,**kwargs)
        with patch('mads_research_writer.atomic_publish',side_effect=race):
            with self.assertRaisesRegex(ValueError,'TRANSACTION_REF_CONFLICT|RECEIPT_MISSING_OR_SYMBOLIC'): self.run_write(c)
        self.unchanged()
    def test_expiry_prepared(self):
        self.configure(); c=self.candidate()
        with patch('mads_research_writer.time.monotonic',side_effect=[0,0,601]):
            with self.assertRaisesRegex(ValueError,'EXPIRED_WHILE_PREPARED'): self.run_write(c)
        self.unchanged()
    def test_consumed_replay(self):
        self.configure(); c=self.candidate(); self.run_write(c)
        self.g('update-ref',self.source,self.head)
        with self.assertRaisesRegex(ValueError,'TRANSACTION_REF_CONFLICT'): self.run_write(c)
        self.assertEqual(self.g('rev-parse',self.source),self.head)
    def test_receipt_deleted(self):
        self.configure(); ref=self.g('for-each-ref','--format=%(refname)','refs/heads/mads-research-admission/'); self.g('update-ref','-d',ref)
        with self.assertRaisesRegex(ValueError,'RECEIPT_MISSING'): self.run_write(self.candidate())
        self.unchanged()


if __name__ == '__main__': unittest.main()
