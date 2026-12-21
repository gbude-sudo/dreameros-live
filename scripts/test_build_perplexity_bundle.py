"""The Perplexity plugin bundle keeps Perplexity's published package rules."""
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts import build_perplexity_bundle as b


class PerplexityBundleTest(unittest.TestCase):
    def test_current_repo_builds_a_clean_package(self):
        self.assertEqual(b.check(), [])
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(b.build(Path(tmp))) as zf:
                names = zf.namelist()
                mcp = json.loads(zf.read("mcp.json"))
        self.assertEqual(
            mcp["mcpServers"],
            {"dreameros": {"type": "streamable-http", "url": "https://mcp.dreameros.app/mcp"}},
        )
        roots = {name.split("/")[0] for name in names}
        self.assertEqual(roots, {"plugin.json", "mcp.json", "skills"})
        source = {p.name for p in (b.ROOT / "skills").iterdir() if (p / "SKILL.md").is_file()}
        packed = {n.split("/")[1] for n in names if n.startswith("skills/") and n.count("/") == 2 and n.endswith("/SKILL.md")}
        self.assertEqual(packed, source)

    def _problems(self, plugin_change=None, server_change=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "p"
            root.mkdir()
            shutil.copytree(b.ROOT / "skills", root / "skills")
            plugin = json.loads((b.ROOT / "plugin.json").read_text(encoding="utf-8"))
            mcp = json.loads((b.ROOT / "mcp.json").read_text(encoding="utf-8"))
            plugin.update(plugin_change or {})
            mcp["mcpServers"]["dreameros"].update(server_change or {})
            (root / "plugin.json").write_text(json.dumps(plugin), encoding="utf-8")
            (root / "mcp.json").write_text(json.dumps(mcp), encoding="utf-8")
            return " ".join(b.check(root))

    def test_refuses_what_perplexity_would_skip_or_reject(self):
        self.assertEqual(self._problems(), "")
        self.assertIn("reserved", self._problems({"name": "project"}))
        self.assertIn("1,024", self._problems({"description": "x" * 1025}))
        self.assertIn("headers", self._problems(server_change={"headers": {"X-Test": "1"}}))
        self.assertIn("fixed https", self._problems(server_change={"url": "https://${HOST}/mcp"}))
        self.assertIn("type must be", self._problems(server_change={"type": "stdio"}))


if __name__ == "__main__":
    unittest.main()
