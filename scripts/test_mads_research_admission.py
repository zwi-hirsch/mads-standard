import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from mads_research_admission import admit, PREFIX


class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / 'canonical.git'
        self.g('init','--bare','-q')
        self.g('config','user.name','Fixture'); self.g('config','user.email','fixture@example.invalid')
        self.head = self.g('commit-tree',self.g('mktree',data=b''),'-m','source')
        self.tree = self.g('rev-parse',self.head+'^{tree}')
        self.source = 'refs/heads/source'; self.policy = 'refs/heads/policy'
        self.guards = {'refs/heads/stop':self.head,'refs/heads/lease':self.head}
        for ref in [self.source,*self.guards]: self.g('update-ref',ref,self.head)
        self.now=dt.datetime(2026,11,29,0,0,tzinfo=dt.timezone.utc)
        self.a=dict(schema='mads.research.anchor.v1',task='F1',head=self.head,tree=self.tree,author='dev',risk='NORMAL',kind='FEATURE',stop=False,mode='NORMAL',exception_task=None,max_age_days=30,reviewers=['owner','qa'],locks={})
        self.r={k:self.a[k] for k in ('task','head','tree','author','risk','locks')}
        self.r.update(schema='mads.research.record.v1',date='2026-11-28',requirements='req',acceptance='test',constraints='none',reuse='stdlib',rationale='best',dependency_plan='none',validation='tested',sources=[dict(url='https://example.org/a',revision='1',finding='a',date='2026-11-28'),dict(url='https://example.org/b',revision='1',finding='b',date='2026-11-28')],alternatives=[dict(id='a',assessment='a'),dict(id='b',assessment='b')],selected='a')
        self.a['record']=self.publish('record.json',self.r)
        review={k:self.a[k] for k in ('task','head','tree','kind','risk','author','record')}
        review.update(schema='mads.research.review.v1',reviewer='owner',reason='reviewed',date='2026-11-28',verdict='APPROVED')
        self.a['review']=self.publish('review.json',review)
        self.row=dict(id='F1',state='READY',order='O1',role='dev',kind='FEATURE',risk='NORMAL',depends_on=[],research=self.a)
        self.p=dict(schema='mads.research.admission.v1',project='test',issued_at='2026-11-28T23:55:00Z',expires_at='2026-11-29T00:05:00Z',stop=False,mode='NORMAL',exception_task=None,role='dev',epoch=2,lease_active=True,lease_expires='2027-03-01T00:00:00Z',order='O1',queue='Q1',guards=self.guards,source_ref=self.source,head=self.head,locks={},tasks=[self.row])

    def g(self,*args,data=None):
        return subprocess.check_output(['git','--git-dir',str(self.repo),*args],input=data,stderr=subprocess.DEVNULL).decode().strip()

    def publish(self,path,obj):
        raw=json.dumps(obj).encode(); b=self.g('hash-object','-w','--stdin',data=raw)
        parts=path.split('/'); name=parts.pop(); tree=self.g('mktree',data=f'100644 blob {b}\t{name}\n'.encode())
        for part in reversed(parts): tree=self.g('mktree',data=f'040000 tree {tree}\t{part}\n'.encode())
        c=self.g('commit-tree',tree,'-p',self.head,'-m',path)
        return dict(commit=c,path=path,blob=b)

    def setup_policy(self):
        pin=self.publish('admission/research-policy.json',self.p); self.g('update-ref',self.policy,pin['commit'])
        self.b=pin['blob']; self.digest=hashlib.sha256(json.dumps(self.p).encode()).hexdigest()

    def run_gate(self,task='F1',role='dev',digest=None,now=None):
        return admit(self.repo,self.policy,self.b,digest or self.digest,task,role,now or self.now)

    def deny(self,reason):
        self.setup_policy()
        with self.assertRaisesRegex(ValueError,reason): self.run_gate()
        self.assertEqual(self.g('for-each-ref',PREFIX),'')

    def test_admit_and_replay(self):
        self.setup_policy(); out=self.run_gate(); self.assertEqual(out['status'],'RESEARCH_ADMISSION_RECORDED'); self.assertFalse(out['source_write_authorized']); self.assertEqual(self.g('rev-parse',out['receipt']),out['policy'])
        with self.assertRaises(subprocess.CalledProcessError): self.run_gate()
    def test_untrusted_digest(self):
        self.setup_policy()
        with self.assertRaisesRegex(ValueError,'UNTRUSTED_POLICY'): self.run_gate(digest='0'*64)
    def test_stop(self):
        self.p['stop']=True; self.deny('STOP_OR_MODE')
    def test_expiry(self):
        self.p['expires_at']='2026-11-29T00:00:00Z'; self.deny('POLICY_EXPIRED')
    def test_lease(self):
        self.p['lease_active']=False; self.deny('LEASE_OR_ROLE')
    def test_lease_expiry(self):
        self.p['lease_expires']='2026-11-28T00:00:00Z'; self.deny('LEASE_OR_ROLE')
    def test_wrong_role(self):
        self.setup_policy()
        with self.assertRaisesRegex(ValueError,'LEASE_OR_ROLE'): self.run_gate(role='other')
    def test_not_ready(self):
        self.row['state']='BLOCKED'; self.deny('NOT_READY')
    def test_order_mismatch(self):
        self.row['order']='O2'; self.deny('NOT_READY')
    def test_dependency(self):
        self.row['depends_on']=['F0']; self.deny('DEPENDENCY_BLOCKED')
    def test_duplicate_task(self):
        self.p['tasks'].append(self.row); self.deny('TASK_ID')
    def test_fake_fix(self):
        self.row['kind']='NARROW_FIX'; self.deny('ANCHOR_BINDING')
    def test_intake(self):
        self.p['mode']=self.a['mode']='INTAKE_ONLY'; self.deny('INTAKE_ONLY')
    def test_narrow_intake(self):
        self.p['mode']=self.a['mode']='INTAKE_ONLY'; self.p['exception_task']=self.a['exception_task']='F1'; self.setup_policy(); self.assertEqual(self.run_gate()['research'],'READY_FOR_IMPLEMENTATION')
    def test_guard_drift(self):
        self.setup_policy(); other=self.g('commit-tree',self.tree,'-p',self.head,'-m','stop'); self.g('update-ref','refs/heads/stop',other)
        with self.assertRaisesRegex(ValueError,'REF_DRIFT'): self.run_gate()
    def test_symbolic_source(self):
        self.setup_policy(); self.g('symbolic-ref',self.source,'refs/heads/stop')
        with self.assertRaisesRegex(ValueError,'REF_MISSING_OR_SYMBOLIC'): self.run_gate()
    def test_missing_record(self):
        self.a['record']=None; self.deny('UNREVIEWED_RECORD')
    def test_atomic_guard_race(self):
        self.setup_policy(); other=self.g('commit-tree',self.tree,'-p',self.head,'-m','concurrent stop')
        real_run=subprocess.run
        def race(*args,**kwargs):
            if 'update-ref' in args[0] and '--stdin' in args[0]:
                real_run(['git','--git-dir',str(self.repo),'update-ref','refs/heads/stop',other],check=True)
            return real_run(*args,**kwargs)
        with patch('mads_research_admission.subprocess.run',side_effect=race):
            with self.assertRaises(subprocess.CalledProcessError): self.run_gate()
        self.assertEqual(self.g('for-each-ref',PREFIX),'')
    def test_git_env(self):
        self.setup_policy()
        with patch.dict('os.environ',{'GIT_DIR':'/tmp/evil'}):
            with self.assertRaisesRegex(ValueError,'UNTRUSTED_GIT_ENV'): self.run_gate()


if __name__ == '__main__': unittest.main()
