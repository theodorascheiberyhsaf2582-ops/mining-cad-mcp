from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
for skill in ("3dmine-control", "ventsim-control", "mining-cad", "solidcraft-control"):
    sys.path.insert(0, str(ROOT / "skills" / skill / "scripts"))

from unittest.mock import patch
import gzip
import hashlib
import json
import sync_store as S
import sync_model as M
import vent_bridge as V


def record(quantity, title="Sample"):
    # Synthetic, minimal complete record. No Ventsim binary or model is needed.
    return (f"4.0\t{title}\nMAIN\tUnique No\tBranch Name\tQuantity\tLength\tResistance Type\t"
            f"Pressure Fan\tFan Power\tResistance Total\t\n\t7\tLink\t{quantity}\t20\t0\t0\t0\t0\n"
            "END\tMAIN\nENDFILE\n").encode("utf8")


def entry(data):
    return dict(working_hashes={"ventsim":data["sha256"]},vent_payload_sha256=data['payload_sha256'])


class AirflowReceipts(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name).resolve()
        self.path=self.folder/"export.vsm"
    def parse(self,raw):
        self.path.write_bytes(raw)
        return V.read(self.path,complete=True)[0]

    @patch.object(S,"receipt")
    def test_changed_wrapper_is_still_old_payload(self,receipt):
        zero=record(0)
        first=self.parse(gzip.compress(zero,mtime=121))
        last=self.parse(record(12))
        head=dict(history=[entry(first),entry(last)])
        for raw in (gzip.compress(zero,mtime=122),zero,b"\xef\xbb\xbf"+zero.replace(b"\n",b"\r\n")):
            data=self.parse(raw)
            self.assertNotEqual(first['sha256'],data['sha256'])
            self.assertEqual(first['payload_sha256'],data['payload_sha256'])
            with self.assertRaisesRegex(ValueError,"第 1 版"):
                S._vent_history(self.folder,head,data)
        # Identical current content after a reset is allowed, including duplicate history.
        S._vent_history(self.folder,dict(history=[entry(last)]*3),self.parse(gzip.compress(record(12))))
        S._vent_history(self.folder,head,self.parse(record(11)))
        with self.assertRaises(ValueError):self.parse(zero.split(b"ENDFILE")[0])
        with self.assertRaises(ValueError):self.parse(zero+b"trailing")

    def test_legacy_digest_verifies_then_reads_without_rewriting(self):
        self.path.write_bytes(gzip.compress(record(0),mtime=123))
        pin=hashlib.sha256(self.path.read_bytes()).hexdigest()
        meta={"files":{self.path.name:pin}}
        receipt=self.folder/"回执.json"
        receipt.write_text(json.dumps(meta),"utf8")
        head={"history":[dict(sha256=M.digest(meta),working_hashes={"ventsim":pin}),
                         dict(vent_payload_sha256="7"*64,working_hashes={"ventsim":"0"*64})]}
        old=V.read(self.path,complete=True)[0]
        def check():
            S._vent_history(self.folder,head,old)
        with patch.object(S,"version",return_value=(self.folder,dict(files={"ventsim":self.path.name}))), \
                patch.object(S,"receipt",return_value=(self.folder,meta)):
            snapshot={p.name:p.read_bytes() for p in self.folder.iterdir()}
            with self.assertRaisesRegex(ValueError,"第 1 版"):check()
            self.assertEqual(snapshot,{p.name:p.read_bytes() for p in self.folder.iterdir()})
            self.path.write_bytes(record(0))
            with self.assertRaisesRegex(ValueError,"历史 VSM 已变化"):check()

    def test_zero_or_partial_and_off_balance_are_not_saved_flows(self):
        spec=M.example()["spec"]
        q=dict(enumerate([20.,20.,10.,10.,10.,10.,20.,20.,20.,20.,0.,0.],1))
        M.check_observation(spec,q)
        for sample in ({k:0. for k in q},{1:20.},q|{1:-20.},q|{1:19.91},q|{3:10.8},
                       q|{5:float("nan")},q|{1:0.},q|{7:1e44}):
            with self.subTest(q=sample), self.assertRaises(ValueError):M.check_observation(spec,sample)
        spec['airways'][0]['fixed_flow_m3s']=.001
        with self.assertRaisesRegex(ValueError,"指定风量"):M.check_observation(spec,q|{1:0.})
