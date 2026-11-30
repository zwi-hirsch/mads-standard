import concurrent.futures
import hashlib
import tempfile
import unittest
from pathlib import Path
from universal_pool import register, plan, git, PREFIX


def key(n):
    return hashlib.sha256(str(n).encode()).hexdigest()


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.repo=Path(self.tmp.name)/'repo.git'
        git(self.tmp.name,'init','--bare',str(self.repo))
        git(self.repo,'config','user.name','Fixture'); git(self.repo,'config','user.email','fixture@example.invalid')

    def test_twenty_concurrent(self):
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as e:
            rows=list(e.map(lambda n:register(self.repo,key(n),True),range(20)))
        self.assertEqual(len({x['agent_id'] for x in rows}),20)
        self.assertEqual(len(git(self.repo,'for-each-ref','--format=%(refname)',PREFIX).splitlines()),40)
        self.assertTrue(all(not x['authority_granted'] for x in rows))

    def test_recovery(self):
        a=register(self.repo,key(1),True); b=register(self.repo,key(1))
        self.assertEqual(a['agent_id'],b['agent_id']); self.assertTrue(b['recovered'])

    def test_same_principal_concurrent(self):
        def enroll(_):
            try: return register(self.repo,key(1),True)
            except ValueError as exc:
                self.assertIn(str(exc),('REGISTRY_INCONSISTENT','ENROLLMENT_RECONCILE_REQUIRED'))
                return register(self.repo,key(1))
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as e:
            rows=list(e.map(enroll,range(8)))
        self.assertEqual(len({x['agent_id'] for x in rows}),1)
        self.assertEqual(len(git(self.repo,'for-each-ref','--format=%(refname)',PREFIX).splitlines()),2)

    def test_no_enrollment(self):
        with self.assertRaisesRegex(ValueError,'ENROLLMENT_DENIED'): register(self.repo,key(2))

    def test_bad_key(self):
        with self.assertRaisesRegex(ValueError,'PRINCIPAL_KEY'): register(self.repo,'owner',True)

    def test_missing_reverse(self):
        a=register(self.repo,key(1),True)
        git(self.repo,'update-ref','-d',PREFIX+'agents/'+a['agent_id'])
        with self.assertRaisesRegex(ValueError,'REGISTRY_INCONSISTENT'): register(self.repo,key(1),True)


class PoolTests(unittest.TestCase):
    def snapshot(self,n=20):
        agents={str(i):dict(kind='ENGINEERING',active=True,capabilities=['code','test'],independent_review_eligible=True) for i in range(n)}
        tasks=[dict(id=str(i),kind='FIX',profile='any',state='READY',priority=100-i,authorized=True,depends=[],eligible_agents=list(agents),contributors=[],requires=['code'],read=[],write=['p/'+str(i)]) for i in range(n)]
        return dict(stop=False,mode='INTAKE_ONLY',agents=agents,tasks=tasks)

    def test_twenty_without_specialization(self):
        s=self.snapshot(); o=plan(s); self.assertEqual(len(o['suggested']),20)
        self.assertEqual(len({r['agent_id'] for r in o['suggested']}),20); self.assertFalse(o['authority_granted'])

    def test_review_excludes_author(self):
        s=self.snapshot(2); s['tasks'][0].update(kind='QA',contributors=['0'])
        self.assertEqual(plan(s)['suggested'][0]['agent_id'],'1')

    def test_review_needs_verified_eligibility(self):
        s=self.snapshot(1); s['tasks'][0]['kind']='QA'; s['agents']['0']['independent_review_eligible']=False
        self.assertFalse(plan(s)['suggested'])

    def test_review_rejects_nonboolean_eligibility(self):
        for value in ('false', 'true', 1, 0, {}, {'verified':False}, None, [], [False]):
            with self.subTest(value=value):
                s=self.snapshot(1); s['tasks'][0]['kind']='QA'
                s['agents']['0']['independent_review_eligible']=value
                self.assertFalse(plan(s)['suggested'])
        s=self.snapshot(1); s['tasks'][0]['kind']='QA'
        del s['agents']['0']['independent_review_eligible']
        self.assertFalse(plan(s)['suggested'])
        s['agents']['0']['independent_review_eligible']=True
        self.assertEqual(plan(s)['suggested'],[{'task':'0','agent_id':'0'}])

    def test_scope_conflict(self):
        s=self.snapshot(2); s['tasks'][1]['write']=s['tasks'][0]['write']
        self.assertEqual(len(plan(s)['suggested']),1)

    def test_capability_and_grant(self):
        s=self.snapshot(2); s['tasks'][0]['requires']=['native']; s['tasks'][1]['eligible_agents']=[]
        self.assertFalse(plan(s)['suggested'])

    def test_stop_and_freeze(self):
        s=self.snapshot(1); s['stop']=True; self.assertFalse(plan(s)['suggested'])
        s['stop']=False; s['tasks'][0]['kind']='DEVELOP'; self.assertFalse(plan(s)['suggested'])

    def test_server_separate(self):
        s=self.snapshot(2); s['agents']['0']['kind']='SERVER'; s['tasks'][0]['kind']='NATIVE'
        self.assertEqual(plan(s)['suggested'],[{'task':'0','agent_id':'0'},{'task':'1','agent_id':'1'}])

    def test_wait_dependency(self):
        s=self.snapshot(2); s['tasks'][0]['depends']=['1']; self.assertEqual(plan(s)['suggested'][0]['task'],'1')


if __name__=='__main__': unittest.main()
