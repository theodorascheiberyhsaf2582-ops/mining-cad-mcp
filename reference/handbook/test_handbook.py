"""Exercise the offline handbook with a matching pair of locally built HTML files."""
import io
import json
from pathlib import Path
import sys
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as h


class Handbook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = h.members(PICKER, ATLAS)
        cls.index = json.loads(cls.items["index.json"])

    def test_standalone(self):
        self.assertEqual(len(self.items), 102)
        for k in ["instruction", "skill", "directory", "home", "guide", "catalog",
                  "register", "pens", "reply_check"]:
            self.assertIn(self.index[k], self.items)
        self.assertEqual(29, sum(len(m["schemas"]) for m in self.index["sheets"].values()))
        self.assertEqual(14, sum(k.startswith(h.SKILL + "/") for k in self.items))
        self.assertEqual(40, self.items[h.HOME].count(b"<a "))
        self.assertEqual({Path(k).suffix for k in self.items},
                         {".yaml", ".md", ".txt", ".json", ".cjs", ".js", ".html"})

    def test_cards(self):
        for name in self.items:
            if name.startswith(h.SKILL + "/"):
                self.assertEqual(self.items[name], (h.ROOT / name).read_bytes())
        for k, v in self.index["sheets"].items():
            self.assertIn(k, self.items[v["card"]].decode().splitlines()[0])
            self.assertEqual(v["lookup"], h.ATLAS + "#" + k)
            self.assertEqual(v["pick"], h.PICKER + "#" + k)
            self.assertEqual(k, json.loads(self.items[v["check"]])["sheet"])
            self.assertEqual(k, json.loads(self.items[v["rules"]])["sheet"])
            self.assertEqual(self.index["version"], json.loads(self.items[v["rules"]])["version"])

    def test_zip(self):
        first = h.archive(self.items)
        self.assertEqual(first, h.archive(dict(reversed(self.items.items()))))
        with zipfile.ZipFile(io.BytesIO(first)) as z:
            self.assertIsNone(z.testzip())
            self.assertEqual(set(z.namelist()), {h.PREFIX + k for k in self.items})
            for key, raw in self.items.items():
                self.assertEqual(z.read(h.PREFIX + key), raw)

    def test_exchanged_pages(self):
        with self.assertRaises(ValueError):
            h.members(ATLAS, PICKER)
        with self.assertRaises(ValueError):
            h.members(PICKER, PICKER)

    def test_mismatch(self):
        for change in ("absent", "modified", "extra"):
            current = self.items.copy()
            if change == "absent":
                del current[h.PICKER]
            elif change == "modified":
                current[h.ATLAS] += b" "
            else:
                current["project.txt"] = b""
            with self.assertRaises(ValueError):
                h.validate(current)

    def test_needs_known_sources(self):
        with self.assertRaises(ValueError):
            h.portable_md("[file](../not-here.md)", "docs/guide.md", self.items)
        with self.assertRaises(ValueError):
            h.portable_md("[file](../../file.txt)", "docs/guide.md", self.items)
        self.assertIn("https://github.com/", h.portable_md("[file](../README.md)", "docs/guide.md", self.items))
        self.assertEqual("[file](../llms.txt)", h.portable_md("[file](../llms.txt)", "docs/guide.md", self.items))


if __name__ == "__main__":
    PICKER = Path(sys.argv.pop(1))
    ATLAS = Path(sys.argv.pop(1))
    unittest.main()
