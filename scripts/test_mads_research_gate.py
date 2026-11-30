import copy
import datetime as dt
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from mads_research_gate import verify, decode


class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.write('lock.json', b'{}')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.head = self.git('rev-parse', 'HEAD')
        self.tree = self.git('rev-parse', 'HEAD^{tree}')
        self.date = dt.date(2026, 11, 28)
        self.a = dict(schema='mads.research.anchor.v1', task='F1', head=self.head, tree=self.tree, author='dev', risk='NORMAL', kind='FEATURE', stop=False, mode='NORMAL', exception_task=None, max_age_days=30, reviewers=['owner', 'qa'], locks={'lock.json': self.git('rev-parse', 'HEAD:lock.json')})
        self.r = {k:self.a[k] for k in ('task','head','tree','author','risk','locks')}
        self.r.update(schema='mads.research.record.v1', date='2026-11-28', requirements='requirement', acceptance='test', constraints='offline', reuse='stdlib', rationale='small', dependency_plan='no dependency', validation='fixture', sources=[dict(url='https://example.org/a', revision='1', finding='a', date='2026-11-28'),dict(url='https://example.org/b', revision='2', finding='b', date='2026-11-28')], alternatives=[dict(id='a', assessment='reuse'),dict(id='b', assessment='new')], selected='a')
        self.review = {k:self.a[k] for k in ('task','head','tree','kind','risk','author')}
        self.review.update(schema='mads.research.review.v1', reviewer='owner', date='2026-11-28', verdict='APPROVED', reason='reviewed')

    def git(self, *args):
        return subprocess.check_output(['git','-C',str(self.repo),*args], stderr=subprocess.DEVNULL).decode().strip()

    def write(self, path, raw):
        (self.repo/path).write_bytes(raw)

    def publish(self, path, value):
        self.write(path, json.dumps(value).encode()); self.git('add',path); self.git('commit','-qm',path)
        return dict(commit=self.git('rev-parse','HEAD'),path=path,blob=self.git('rev-parse','HEAD:'+path))

    def prepare(self):
        self.a['record'] = self.publish('record.json',self.r)
        self.review['record'] = copy.deepcopy(self.a['record'])
        self.a['review'] = self.publish('review.json',self.review)

    def run_gate(self, expected=None, head=None, task='F1'):
        raw=json.dumps(self.a).encode()
        return verify(self.repo,raw,expected or hashlib.sha256(raw).hexdigest(),task,head or self.head,self.date)

    def deny(self, reason):
        with self.assertRaisesRegex(ValueError,reason): self.run_gate()

    def test_valid(self):
        self.prepare(); self.assertEqual(self.run_gate(),'READY_FOR_IMPLEMENTATION')
    def test_anchor_forgery(self):
        self.prepare()
        with self.assertRaisesRegex(ValueError,'UNTRUSTED_ANCHOR'): self.run_gate(expected='0'*64)
    def test_wrong_task(self):
        self.prepare()
        with self.assertRaisesRegex(ValueError,'TASK_DRIFT'): self.run_gate(task='F2')
    def test_wrong_head(self):
        self.prepare()
        with self.assertRaisesRegex(ValueError,'HEAD_DRIFT'): self.run_gate(head=self.git('rev-parse','HEAD'))
    def test_wrong_tree(self):
        self.prepare(); self.a['tree']='0'*40; self.deny('TREE_DRIFT')
    def test_stop(self):
        self.prepare(); self.a['stop']=True; self.deny('STOP_OR_MODE')
    def test_intake(self):
        self.prepare(); self.a['mode']='INTAKE_ONLY'; self.deny('INTAKE_ONLY')
    def test_narrow_intake(self):
        self.prepare(); self.a.update(mode='INTAKE_ONLY',exception_task='F1'); self.assertEqual(self.run_gate(),'READY_FOR_IMPLEMENTATION')
    def test_lock(self):
        self.prepare(); self.a['locks']['lock.json']='0'*40; self.deny('BLOB_DRIFT')
    def test_record_pin(self):
        self.prepare(); self.a['record']['blob']='0'*40; self.deny('UNREVIEWED_RECORD')
    def test_self_review(self):
        self.review['reviewer']='dev'; self.a['reviewers'].append('dev'); self.prepare(); self.deny('REVIEW_AUTHORITY')
    def test_unreviewed(self):
        self.review['verdict']='DRAFT'; self.prepare(); self.deny('UNREVIEWED_RECORD')
    def test_stale(self):
        self.r['date']='2026-09-01'; self.prepare(); self.deny('STALE_OR_FUTURE')
    def test_future(self):
        self.review['date']='2026-11-29'; self.prepare(); self.deny('STALE_OR_FUTURE')
    def test_missing_sources(self):
        self.r['sources']=[]; self.prepare(); self.deny('SOURCES')
    def test_duplicate_sources(self):
        self.r['sources'][1]=copy.deepcopy(self.r['sources'][0]); self.prepare(); self.deny('DUPLICATE_SOURCES')
    def test_selection(self):
        self.r['selected']='unknown'; self.prepare(); self.deny('SELECTION')
    def test_missing_rationale(self):
        self.r['rationale']=' '; self.prepare(); self.deny('MISSING_FIELD')
    def test_high_risk(self):
        self.a['risk']=self.r['risk']=self.review['risk']='HIGH'; self.review.update(independent_reviewer='owner',validation_verdict='PASS'); self.prepare(); self.deny('HIGH_RISK_REVIEW')
    def test_high_risk_valid(self):
        self.a['risk']=self.r['risk']=self.review['risk']='HIGH'; self.review.update(independent_reviewer='qa',validation_verdict='PASS'); self.prepare(); self.assertEqual(self.run_gate(),'READY_FOR_IMPLEMENTATION')
    def test_fix(self):
        self.a['kind']=self.review['kind']='NARROW_FIX'; self.review.update(verdict='NOT_APPLICABLE',record=None); self.a['record']=None; self.a['review']=self.publish('review.json',self.review); self.assertEqual(self.run_gate(),'NOT_APPLICABLE')
    def test_fake_fix(self):
        self.prepare(); self.a['kind']='NARROW_FIX'; self.deny('REVIEW_BINDING')
    def test_review_blob_forgery(self):
        self.prepare(); self.a['review']['blob']='0'*40; self.deny('BLOB_DRIFT')
    def test_path_traversal(self):
        self.prepare(); self.a['review']['path']='../review.json'; self.deny('INVALID_PIN')
    def test_duplicate_key(self):
        with self.assertRaisesRegex(ValueError,'DUPLICATE_KEY'): decode(b'{"task":"a","task":"b"}')
    def test_nonfinite(self):
        with self.assertRaisesRegex(ValueError,'NONFINITE_JSON'): decode(b'{"x":NaN}')


if __name__ == '__main__': unittest.main()
