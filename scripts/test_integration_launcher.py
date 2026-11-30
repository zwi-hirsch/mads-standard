import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import integration_launcher as launcher
import integration_stage as st
from integration_train import git
import test_integration_stage as fixtures


@unittest.skipUnless(sys.platform == 'linux' and os.geteuid() == 0, 'requires isolated Linux root fixture for actual UID separation')
class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.StageTests(); self.f.setUp(); self.addCleanup(self.f.doCleanups)
        self.repo = self.f.repo
        self.repo.chmod(0o700)
        self.stop_ref, self.claim_ref = self.f.required
        self.claims = dict(schema='mads.claims.v1', project='fixture', tasks={r['id']:dict({k:r[k] for k in ('author','head','base','paths','kind','review_commit')},state='REVIEWED',epoch=1,session='session') for r in self.f.rows})
        self.stop = dict(schema='mads.stop.v1', project='fixture', stop=False, mode='INTAKE_ONLY')
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name); self.path.chmod(0o755)
        self.config = self.path/'launcher.json'
        self.sock = self.path/'stage.sock'
        self.listener = socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.addCleanup(self.listener.close); self.listener.bind(str(self.sock)); self.sock.chmod(0o666); self.listener.listen(1); self.listener.settimeout(5)

    def configure(self, **kw):
        for ref, path, data in [(self.stop_ref,'mads/stop.json',self.stop),(self.claim_ref,'mads/claims.json',self.claims)]:
            h=self.f.commit(None,{path:st.canonical(data)}); git(self.repo,'update-ref',ref,h); self.f.guards[ref]=h
        h,d=self.f.policy()
        cfg=dict(schema='mads.integration.launcher.v1',project='fixture',repo=str(self.repo),principals={'65534':'integrator'},stop_ref=self.stop_ref,claim_ref=self.claim_ref,required_guards=self.f.required,trains={'train1':dict(integrator='integrator',policy_ref=self.f.policy_ref,policy_commit=h,policy_digest=d)})
        cfg.update(kw); self.config.write_bytes(st.canonical(cfg)); self.config.chmod(0o600)

    def request(self, payload=b'{"train_id":"train1"}\n', uid=65534):
        code='import socket,sys; s=socket.socket(socket.AF_UNIX); s.connect(sys.argv[1]); s.sendall(bytes.fromhex(sys.argv[2])); s.shutdown(socket.SHUT_WR); print(s.makefile("rb").readline().decode())'
        with subprocess.Popen([sys.executable,'-c',code,str(self.sock),payload.hex()],user=uid,group=uid,extra_groups=[],stdout=subprocess.PIPE,stderr=subprocess.PIPE) as p:
            conn,_=self.listener.accept()
            with conn: out=launcher.handle(conn,self.config)
            raw,err=p.communicate(timeout=5); self.assertEqual(p.returncode,0,err); self.assertEqual(json.loads(raw),out)
        return out

    def test_actual_peer_and_direct_write_denial(self):
        self.configure()
        raw=subprocess.run(['git','--git-dir',str(self.repo),'update-ref','refs/heads/main',self.f.rows[0]['head']],user=65534,group=65534,extra_groups=[],capture_output=True)
        self.assertNotEqual(raw.returncode,0)
        self.assertEqual(self.request()['status'],'STAGED_NOT_ACCEPTED')
        self.assertEqual(st.direct(self.repo,'refs/heads/main'),self.f.base)

    def test_unenrolled_peer(self):
        self.configure(); self.assertEqual(self.request(uid=65533)['status'],'BLOCKED'); self.f.assert_unstaged()

    def test_forged_identity_or_pin(self):
        self.configure(); self.assertEqual(self.request(b'{"train_id":"train1","actor":"integrator"}\n')['status'],'BLOCKED'); self.f.assert_unstaged()

    def test_actual_stop_overrides_policy(self):
        self.stop['stop']=True; self.configure(); self.assertEqual(self.request()['status'],'BLOCKED'); self.f.assert_unstaged()

    def test_claim_mismatch(self):
        self.claims['tasks']['A']['epoch']=0; self.configure(); self.assertEqual(self.request()['status'],'BLOCKED'); self.f.assert_unstaged()

    def test_revoked_claim(self):
        self.claims['tasks']['A']['state']='REVOKED'; self.configure(); self.assertEqual(self.request()['status'],'BLOCKED'); self.f.assert_unstaged()

    def test_unprotected_configuration(self):
        self.configure(); self.config.chmod(0o666); self.assertEqual(self.request()['status'],'BLOCKED'); self.f.assert_unstaged()

    def test_nonprivate_repo(self):
        self.configure(); self.repo.chmod(0o755); self.assertEqual(self.request()['reason'],'REPO_NOT_PRIVATE'); self.f.assert_unstaged()

    def test_unknown_train(self):
        self.configure(); self.assertEqual(self.request(b'{"train_id":"wrong"}\n')['status'],'BLOCKED'); self.f.assert_unstaged()

    def test_replay_keeps_receipt(self):
        self.configure(); a=self.request(); self.assertEqual(a['status'],'STAGED_NOT_ACCEPTED'); self.assertEqual(self.request()['status'],'BLOCKED'); self.assertEqual(st.direct(self.repo,a['ref']),a['head'])


if __name__ == '__main__': unittest.main()
