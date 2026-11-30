import tempfile
import unittest
from pathlib import Path
from integration_train import assemble, git


class TrainTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name) / 'bare.git'
        git(self.tmp.name, 'init', '--bare', str(self.repo))
        git(self.repo, 'config', 'user.name', 'Fixture')
        git(self.repo, 'config', 'user.email', 'fixture@example.invalid')
        self.base = self.commit(None, {'a.py':b'old', 'docs/a.md':b'old', 'obsolete':b'old'})
        git(self.repo, 'update-ref', 'refs/heads/main', self.base)

    def commit(self, base, files):
        with tempfile.TemporaryDirectory() as tmp:
            idx = Path(tmp) / 'index'
            if base: git(self.repo, 'read-tree', base, index=idx)
            for p, value in files.items():
                if value is None: mode, sha = '0', '0'*40
                else:
                    mode, body = value if isinstance(value, tuple) else ('100644', value)
                    sha = git(self.repo, 'hash-object', '-w', '--stdin', data=body).decode().strip()
                git(self.repo, 'update-index', '--index-info', index=idx, data=f'{mode} {sha}\t{p}\n'.encode())
            tree = git(self.repo, 'write-tree', index=idx).decode().strip()
            return git(self.repo, 'commit-tree', tree, *(['-p',base] if base else []), '-m', 'fixture').decode().strip()

    def row(self, name, files, **kw):
        head = self.commit(self.base, files)
        return dict(dict(id=name,head=head,reviewed_head=head,base=self.base,author='a',reviewer='b',paths=list(files)),**kw)

    def test_disjoint_code_and_architecture(self):
        a=self.row('A', {'a.py':b'new'}); b=self.row('B', {'docs/a.md':b'contract'})
        out=assemble(self.repo,self.base,[b,a])
        self.assertEqual(out['tree'],git(self.repo,'rev-parse',self.commit(self.base,{'a.py':b'new','docs/a.md':b'contract'})+'^{tree}').decode().strip())
        self.assertEqual(out['parents'],[self.base,a['head'],b['head']]); self.assertFalse(out['authority_granted'])
        self.assertEqual(git(self.repo,'rev-parse','main').decode().strip(),self.base)

    def test_delete_and_add(self):
        a=self.row('A',{'obsolete':None,'new.md':b'new'})
        out=assemble(self.repo,self.base,[a]); self.assertEqual(out['tree'],git(self.repo,'rev-parse',a['head']+'^{tree}').decode().strip())

    def test_overlap(self):
        with self.assertRaisesRegex(ValueError,'OVERLAPPING'): assemble(self.repo,self.base,[self.row('A',{'a.py':b'x'}),self.row('B',{'a.py':b'y'})])

    def test_case_overlap(self):
        with self.assertRaisesRegex(ValueError,'OVERLAPPING'): assemble(self.repo,self.base,[self.row('A',{'A.py':b'x'}),self.row('B',{'a.py':b'y'})])

    def test_self_review(self):
        with self.assertRaisesRegex(ValueError,'INDEPENDENT'): assemble(self.repo,self.base,[self.row('A',{'a.py':b'x'},reviewer='a')])

    def test_review_drift(self):
        with self.assertRaisesRegex(ValueError,'STALE'): assemble(self.repo,self.base,[self.row('A',{'a.py':b'x'},reviewed_head=self.base)])

    def test_base_drift(self):
        with self.assertRaisesRegex(ValueError,'STALE'): assemble(self.repo,self.base,[self.row('A',{'a.py':b'x'},base='a'*40)])

    def test_scope(self):
        with self.assertRaisesRegex(ValueError,'OUT_OF_SCOPE'): assemble(self.repo,self.base,[self.row('A',{'a.py':b'x'},paths=['b.py'])])

    def test_protected(self):
        with self.assertRaisesRegex(ValueError,'SCOPE'): assemble(self.repo,self.base,[self.row('A',{'AGENTS.md':b'x'})])

    def test_symlink(self):
        with self.assertRaisesRegex(ValueError,'UNSAFE_MODE'): assemble(self.repo,self.base,[self.row('A',{'link':('120000',b'outside')})])

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,'DUPLICATE'): assemble(self.repo,self.base,[self.row('A',{'a.py':b'x'}),self.row('A',{'b.py':b'y'})])

    def test_no_changes(self):
        with self.assertRaisesRegex(ValueError,'EMPTY_DIFF'): assemble(self.repo,self.base,[self.row('A',{'a.py':b'old'})])


if __name__ == '__main__': unittest.main()
