"""Checked projections of an existing mine in an isolated SolidCraft tab."""
from __future__ import annotations

import json
import time

from solid_live import Client, require
from live_sections import metric


def report(c, doc):
    return c.tool("inspect_design", document=doc, timeline="summary", measure=True,
                  sketches=False, joints=False, limit=2500)


def build(folder, name, chart, spec):
    """Build once, before opening the live document. Never write to an existing .sc."""
    path = folder / (name+".sc")
    require(path.parent == folder and not path.exists(), "联动副本必须使用未占用的文件名。")
    with Client(folder,timeout=120) as c:
        commands = chart.commands(spec)
        result = c.tool("batch",commands=commands,verbose=False,auto_rollback=True)
        require(result["ok"] and result["completed"]==len(commands),"SolidCraft 未完成全部参数化特征。")
        doc = c.cmd("document.revision")["document_id"]
        proof = chart.verify(spec,report(c,doc))
        joints,other = chart.crossings(c.cmd("inspect.interference", doc))
        if joints:
            marked = c.cmd("inspect.interference",doc,exclude_pairs=joints)
            require(not marked["unchecked"] and not marked["budget_exceeded"] and not marked["truncated"],
                    "SolidCraft 未完成交汇复核。")
        # Keep the independently measured, unfiltered result. No silent waiver.
        proof.update(shared_endpoint_pairs=len(joints),other_pairs=other,net_volume=False)
        require(not other, f"有 {len(other)} 对无共同端点的实体相交，请先复核交叉关系。")
        require(not path.exists(),"不能覆盖已有的参数化文档。")
        c.cmd("file.save",doc,path=str(path))
        require(path.is_file() and path.stat().st_size>0,"未生成联动副本。")
        return path,proof


class Document:
    """One exact identity. Loss, path change, stale counter or unsupported edits stop a push."""
    def __init__(self, client, path, chart):
        self.client, self.chart, self.path = client,chart,path.resolve(strict=True)
        self.identity = self.rev = None
        self.stamp = time.monotonic()
        self.proof = None

    def identify(self):
        from pathlib import Path
        data = self.client.cmd("document.list")
        matches = [d for d in data["documents"] if d.get("path") and Path(d["path"])==self.path]
        require(len(matches)==1, "未找到唯一的本轮 SolidCraft 联动标签页。")
        doc = matches[0]["document_id"]
        require(type(doc) in (int,str) and bool(doc) and self.identity in (None,doc),
                "标签页已换代。请重新连接联动副本。")
        self.identity = doc
        return doc

    def revision(self):
        msg = self.client.cmd("document.revision", self.identity)
        rev = msg["revision"]
        require(msg["document_id"]==self.identity and type(rev) is int and 0<=rev<2**53,
                "联动标签页或修订号无效。")
        return rev

    def changed(self):
        return self.revision()!=self.rev

    def formulas(self, spec):
        # One read-only export IN MEMORY. Never run, save or replay the returned script.
        out = self.client.cmd("timeline.export_script", self.identity)
        rows = out["script"]["commands"]
        parameters = self.chart.parameters(spec)
        expected = self.chart.definitions(spec)
        require(not out["omitted"] and not out["path"] and out["steps"]==len(rows)==len(parameters)+len(expected),
                "原生设计步骤不完整。")
        actual = []
        for row in rows:
            if row["command"]=="parameters.add":
                name = row["params"]["name"]
                require(name in parameters, "新增或重复的联动参数。")
                del parameters[name]
            else:
                require(row["command"]=="timeline.add", "发现非联动步骤，已暂停。")
                data = row["params"]["feature"]
                n = len(actual)
                require(n<len(expected) and data["id"]==n+1
                        and data["type"]==("box" if "corner" in expected[n] else "move")
                        and data["suppressed"] is False, "原生特征顺序或状态已更改。")
                actual.append({k:v for k,v in data.items() if k not in
                               ("id","name","type","param_names","suppressed")})
        require(not parameters and actual==expected,
                "SolidCraft 的参数公式或轴向已被改写。不会覆盖独立建模改动。")

    def sample(self, spec, patch, *, baseline=False, expected=None):
        """A concurrent edit on either side never silently wins."""
        doc = self.identify()
        before = self.revision()
        require(expected in (None,before),"SolidCraft 读回时又发生修改，已暂停。")
        info = report(self.client, doc)
        delta = self.chart.read_parameters(spec,info)
        require(not baseline or not delta,"联动文档已偏离要连接的基准版本。")
        candidate = patch(spec,delta) if delta else spec
        proof = self.chart.verify(candidate,info)
        self.formulas(candidate)
        self.identify()
        require(before==self.revision(),"取样过程中 SolidCraft 又发生修改，未接收。")
        self.proof, self.rev = proof, before
        self.stamp = time.monotonic()
        return candidate,delta

    def write(self, old, spec):
        """The test and the finite value changes run in ONE native script, with rollback."""
        before = self.chart.parameters(old)
        after = self.chart.parameters(spec)
        changes = [dict(name=name,expression=metric(val))
                   for name,val in after.items() if abs(val-before[name])>1.e-9]
        self.identify()
        require(self.rev is not None and not self.changed(), "SolidCraft 有尚未接收的本地改动。")
        if not changes:
            return 0
        require(len(changes)<=64,"单次联动参数多于 64 个。请分步编辑。")
        # No code or identifier is taken from an external document. Numeric strings are
        # formatted from validated geometry, and parameter names come from Chart.
        source = ("const r=cmd('document.revision',{});"
                  "check(r.document_id==="+json.dumps(self.identity)+" && r.revision==="+str(self.rev)+
                  ",'stale SolidCraft document'); const edits="+json.dumps(changes,allow_nan=False)+
                  ";for(const p of edits)cmd('parameters.change',p);cmd('document.revision',{})")
        result = self.client.tool("run_script",document=self.identity,source=source,deltas=False)
        require(result["ok"] and result["commands"]==len(changes)
                and result["value"]["document_id"]==self.identity, "未能核实 SolidCraft 写入结果。")
        self.sample(spec,None,baseline=True,expected=result["value"]["revision"])
        return len(changes)
