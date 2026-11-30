import unittest
from parallel_flow import plan


def task(i, role, path, **kw):
    return dict(dict(id=i,role=role,kind='DEVELOP',state='READY',authorized=True,
                     priority=1,age=0,depends=[],read=[],write=[path]),**kw)


def snapshot(*tasks, mode='NORMAL', stop=False):
    return dict(tasks=list(tasks),mode=mode,stop=stop,roles={
        'a':dict(kind='ENGINEERING',active=True), 'b':dict(kind='ENGINEERING',active=True),
        'c':dict(kind='ENGINEERING',active=True), 'server':dict(kind='SERVER',active=True)})


class PlannerTests(unittest.TestCase):
    def test_independent_lanes(self):
        r=plan(snapshot(task('1','a','core/a'),task('2','b','ui/b'),task('3','c','net/c')))
        self.assertEqual(r['suggested'],['1','2','3']); self.assertFalse(r['authority_granted'])
    def test_write_prefix_conflict(self):
        r=plan(snapshot(task('1','a','core'),task('2','b','core/a'),task('3','c','ui')))
        self.assertEqual(r['suggested'],['1','3']); self.assertEqual(r['blocked']['2'],'SCOPE_CONFLICT')
    def test_read_write_conflict(self):
        r=plan(snapshot(task('1','a','core/a'),task('2','b','ui',read=['core'])))
        self.assertEqual(r['blocked']['2'],'SCOPE_CONFLICT')
    def test_shared_reads(self):
        r=plan(snapshot(task('1','a','a',read=['contract']),task('2','b','b',read=['contract'])))
        self.assertEqual(r['suggested'],['1','2'])
    def test_running_conflict(self):
        r=plan(snapshot(task('1','a','core',state='RUNNING'),task('2','b','core/a'),task('3','c','ui')))
        self.assertEqual(r['suggested'],['3'])
    def test_dependency(self):
        r=plan(snapshot(task('1','a','a'),task('2','b','b',depends=['1'])))
        self.assertEqual(r['blocked']['2'],'DEPENDENCY')
    def test_dependency_done(self):
        r=plan(snapshot(task('1','a','a',state='DONE'),task('2','b','b',depends=['1'])))
        self.assertEqual(r['suggested'],['2'])
    def test_cycle(self):
        with self.assertRaisesRegex(ValueError,'CYCLE'): plan(snapshot(task('1','a','a',depends=['2']),task('2','b','b',depends=['1'])))
    def test_unknown_dependency(self):
        with self.assertRaisesRegex(ValueError,'UNKNOWN'): plan(snapshot(task('1','a','a',depends=['2'])))
    def test_server_role(self):
        r=plan(snapshot(task('1','server','a'),task('2','server','b',kind='NATIVE')))
        self.assertEqual(r['suggested'],['2']); self.assertEqual(r['blocked']['1'],'SERVER_NOT_DEVELOPER')
    def test_no_deploy_authority(self):
        r=plan(snapshot(task('1','server','a',kind='DEPLOY')))
        self.assertEqual(r['blocked']['1'],'DEPLOY_REQUIRES_SEPARATE_AUTHORITY')
    def test_freeze(self):
        r=plan(snapshot(task('1','a','a'),task('2','b','b',kind='INTAKE'),mode='INTAKE_ONLY'))
        self.assertEqual(r['suggested'],['2']); self.assertEqual(r['blocked']['1'],'INTAKE_ONLY')
    def test_stop(self):
        r=plan(snapshot(task('1','a','a'),stop=True)); self.assertEqual(r['blocked']['1'],'STOP')
    def test_scope_auth(self):
        r=plan(snapshot(task('1','a','a',authorized=False))); self.assertEqual(r['blocked']['1'],'NO_AUTHORITY')
    def test_busy(self):
        r=plan(snapshot(task('1','a','a'),task('2','a','b'))); self.assertEqual(r['blocked']['2'],'ROLE_BUSY')
    def test_all_results_accounted(self):
        r=plan(snapshot(task('old','a','a',state='RESULT_READY',age=4),task('new','b','a/b',state='RESULT_READY',age=1),task('3','c','a/c'),task('4','b','ui')))
        self.assertEqual(r['result_intake'],['old','new']); self.assertEqual(r['blocked']['3'],'PENDING_RESULT'); self.assertEqual(r['suggested'],['4'])
    def test_bad_path(self):
        with self.assertRaisesRegex(ValueError,'INVALID_PATH'): plan(snapshot(task('1','a','a/../b')))
    def test_case_alias(self):
        r=plan(snapshot(task('1','a','Core'),task('2','b','core/x'))); self.assertEqual(r['blocked']['2'],'SCOPE_CONFLICT')
    def test_unknown_impact(self):
        with self.assertRaisesRegex(ValueError,'UNKNOWN_IMPACT'): plan(snapshot(task('1','a','a',write=[])))
    def test_inactive_role(self):
        s=snapshot(task('1','a','a')); s['roles']['a']['active']=False
        self.assertEqual(plan(s)['blocked']['1'],'ROLE_INACTIVE')
    def test_age_priority(self):
        r=plan(snapshot(task('1','a','a',age=1),task('2','a','b',age=10)))
        self.assertEqual(r['suggested'],['2'])


if __name__ == '__main__': unittest.main()
