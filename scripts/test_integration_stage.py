import datetime as dt
import hashlib
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess
import integration_stage as st
from integration_train import git


class StageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)/'bare.git'
        git(self.tmp.name,'init','--bare',str(self.repo))
        git(self.repo,'config','user.name','Fixture'); git(self.repo,'config','user.email','test@example.invalid')
        self.now = dt.datetime.now(dt.timezone.utc)
        self.base = self.commit(None,{'a.py':b'old','docs/a.md':b'old'})
        self.guards = {'refs/heads/main':self.base,'refs/heads/mads-state/stop':self.base,'refs/heads/mads-state/claims':self.base}
        self.rows=[]
        for name,path,body in [('A','a.py',b'new'),('B','docs/a.md',b'contract')]:
            head=self.commit(self.base,{path:body})
            src='refs/heads/submission/'+name; rev='refs/heads/mads-review/'+name
            rec=dict(schema='mads.integration.review.v1',decision='APPROVE_STAGE',task=name,head=head,tree=git(self.repo,'rev-parse',head+'^{tree}').decode().strip(),author='author-'+name,reviewer='reviewer-'+name,base=self.base,paths=[path])
            review=self.commit(None,{st.REVIEW_PATH:st.canonical(rec)})
            self.guards.update({src:head,rev:review})
            self.rows.append(dict(id=name,head=head,reviewed_head=head,base=self.base,author=rec['author'],reviewer=rec['reviewer'],paths=[path],source_ref=src,review_ref=rev,review_commit=review,kind='FIX'))
        for r,h in self.guards.items(): git(self.repo,'update-ref',r,h)
        self.p=dict(schema='mads.integration.stage.v1',stop=False,mode='INTAKE_ONLY',integrator='integrator',project='fixture',train_id='train1',expires_utc=(self.now+dt.timedelta(minutes=5)).isoformat(),guards=self.guards,base_ref='refs/heads/main',base=self.base,submissions=self.rows)
        self.policy_ref='refs/heads/mads-policy/train'
        self.required=['refs/heads/mads-state/stop','refs/heads/mads-state/claims']

    def commit(self, base, files):
        with tempfile.TemporaryDirectory() as d:
            idx=Path(d)/'index'
            if base: git(self.repo,'read-tree',base,index=idx)
            for path,body in files.items():
                sha=git(self.repo,'hash-object','-w','--stdin',data=body).decode().strip()
                git(self.repo,'update-index','--add','--cacheinfo',f'100644,{sha},{path}',index=idx)
            tree=git(self.repo,'write-tree',index=idx).decode().strip()
            return git(self.repo,'commit-tree',tree,*(['-p',base] if base else []),'-m','fixture').decode().strip()

    def policy(self,raw=None):
        raw=st.canonical(self.p) if raw is None else raw
        h=self.commit(None,{st.POLICY_PATH:raw}); git(self.repo,'update-ref',self.policy_ref,h)
        return h,hashlib.sha256(raw).hexdigest()

    def invoke(self, **kw):
        h,d=self.policy(); args=dict(policy_ref=self.policy_ref,policy_commit=h,policy_digest=d,required_guards=self.required,actor='integrator',now=self.now); args.update(kw)
        return st.stage(self.repo,**args)

    def assert_unstaged(self):
        self.assertEqual(git(self.repo,'for-each-ref','--format=%(refname)',st.PREFIX),b'')
        self.assertEqual(st.direct(self.repo,'refs/heads/main'),self.base)

    def test_real_mixed_train(self):
        out=self.invoke(); self.assertFalse(out['main_merge_authorized']); self.assertFalse(out['authority_granted'])
        self.assertEqual(st.direct(self.repo,out['ref']),out['head'])
        self.assertEqual(git(self.repo,'rev-list','--parents','-n','1',out['head']).decode().split(),[out['head'],self.base]+[r['head'] for r in self.rows])
        self.assertEqual(git(self.repo,'show',out['head']+':a.py'),b'new'); self.assertEqual(git(self.repo,'show',out['head']+':docs/a.md'),b'contract')
        self.assertEqual(st.direct(self.repo,'refs/heads/main'),self.base)

    def test_no_overwrite(self):
        out=self.invoke()
        with self.assertRaises((ValueError,subprocess.SubprocessError)): self.invoke()
        self.assertEqual(st.direct(self.repo,out['ref']),out['head'])

    def test_stop(self):
        self.p['stop']=True
        with self.assertRaisesRegex(ValueError,'STOP'): self.invoke()
        self.assert_unstaged()

    def test_wrong_actor(self):
        with self.assertRaisesRegex(ValueError,'INTEGRATOR'): self.invoke(actor='other')
        self.assert_unstaged()

    def test_bad_digest(self):
        with self.assertRaisesRegex(ValueError,'POLICY_DIGEST'): self.invoke(policy_digest=None)
        self.assert_unstaged()

    def test_digest_mismatch(self):
        with self.assertRaisesRegex(ValueError,'POLICY_DIGEST'): self.invoke(policy_digest='0'*64)
        self.assert_unstaged()

    def test_stale_policy_pin(self):
        with self.assertRaisesRegex(ValueError,'POLICY_PIN'): self.invoke(policy_commit=self.base)
        self.assert_unstaged()

    def test_missing_guard(self):
        del self.guards[self.required[0]]
        with self.assertRaisesRegex(ValueError,'MISSING_GUARDS'): self.invoke()
        self.assert_unstaged()

    def test_expired(self):
        self.p['expires_utc']=self.now.isoformat()
        with self.assertRaisesRegex(ValueError,'POLICY_EXPIRY'): self.invoke()
        self.assert_unstaged()

    def test_freeze(self):
        self.rows[0]['kind']='DEVELOP'
        with self.assertRaisesRegex(ValueError,'INTAKE_ONLY'): self.invoke()
        self.assert_unstaged()

    def test_review_mismatch(self):
        self.rows[0]['reviewer']='forged'
        with self.assertRaisesRegex(ValueError,'REVIEW_RECORD_MISMATCH'): self.invoke()
        self.assert_unstaged()

    def test_source_drift(self):
        git(self.repo,'update-ref',self.rows[0]['source_ref'],self.base)
        with self.assertRaisesRegex(ValueError,'GUARD_DRIFT'): self.invoke()
        self.assert_unstaged()

    def test_symbolic_guard(self):
        git(self.repo,'symbolic-ref',self.required[0],'refs/heads/main')
        with self.assertRaisesRegex(ValueError,'REF_MISSING_OR_SYMBOLIC'): self.invoke()
        self.assert_unstaged()

    def test_actual_race_before_prepare(self):
        real=st.atomic_create
        def race(repo,checks,target,commit,deadline):
            git(repo,'update-ref',self.required[0],self.rows[0]['head']); return real(repo,checks,target,commit,deadline)
        with patch.object(st,'atomic_create',side_effect=race), self.assertRaisesRegex(ValueError,'GUARD_DRIFT'): self.invoke()
        self.assert_unstaged()

    def test_cas_race_after_preflight(self):
        real = st.subprocess.Popen
        def race(argv,*args,**kw):
            if 'update-ref' in argv and '--stdin' in argv:
                git(self.repo,'update-ref',self.required[0],self.rows[0]['head'])
            return real(argv,*args,**kw)
        with patch.object(st.subprocess,'Popen',side_effect=race), self.assertRaisesRegex(ValueError,'REF_TRANSACTION_FAILED'): self.invoke()
        self.assert_unstaged()

    def test_symbolic_race_after_preflight(self):
        real = st.subprocess.Popen
        def race(argv,*args,**kw):
            if 'update-ref' in argv and '--stdin' in argv:
                git(self.repo,'symbolic-ref',self.required[0],'refs/heads/main')
            return real(argv,*args,**kw)
        with patch.object(st.subprocess,'Popen',side_effect=race), self.assertRaisesRegex(ValueError,'REF_TRANSACTION_FAILED|REF_MISSING_OR_SYMBOLIC|PREPARED_DRIFT'): self.invoke()
        self.assert_unstaged()

    def test_ambiguous_after_commit(self):
        real=st.direct
        def drift(repo,ref):
            if ref.startswith(st.PREFIX): raise ValueError('simulated readback failure')
            return real(repo,ref)
        with patch.object(st,'direct',side_effect=drift), self.assertRaisesRegex(ValueError,'RECONCILE_REQUIRED'): self.invoke()
        refs=git(self.repo,'for-each-ref','--format=%(refname)',st.PREFIX).decode().splitlines()
        self.assertEqual(len(refs),1)
        old=real(self.repo,refs[0])
        with self.assertRaises((ValueError,subprocess.SubprocessError)): self.invoke()
        self.assertEqual(real(self.repo,refs[0]),old)
        self.assertEqual(real(self.repo,'refs/heads/main'),self.base)

    def test_expiry_in_prepared_transaction(self):
        with self.assertRaisesRegex(ValueError,'EXPIRED_WHILE_PREPARED'):
            st.atomic_create(self.repo,{'refs/heads/main':self.base},st.PREFIX+'a'*64,self.rows[0]['head'],time.monotonic()-1)
        self.assert_unstaged()

    def test_main_not_a_publication_target(self):
        with self.assertRaisesRegex(ValueError,'STAGING_REF_ONLY'):
            st.atomic_create(self.repo,{},'refs/heads/main',self.rows[0]['head'],time.monotonic()+10)
        self.assert_unstaged()

    def test_duplicate_json(self):
        h,d=self.policy(b'{"stop":false,"stop":true}')
        with self.assertRaisesRegex(ValueError,'DUPLICATE_JSON_KEY'):
            st.stage(self.repo,self.policy_ref,h,d,self.required,'integrator',self.now)
        self.assert_unstaged()


if __name__ == '__main__': unittest.main()
