"""The OpenAI plugin bundle holds only the portable files and keeps the rules."""
import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts import build_openai_bundle as b


class BundleTest(unittest.TestCase):
    def test_current_repo_passes_and_zip_holds_only_portable_files(self):
        self.assertEqual(b.check(), [])
        with tempfile.TemporaryDirectory() as tmp:
            target = b.build(Path(tmp))
            names = zipfile.ZipFile(target).namelist()
        self.assertIn("plugin.json", names)
        self.assertIn("mcp.json", names)
        self.assertIn("assets/icon.png", names)
        self.assertTrue(any(n.startswith("skills/") and n.endswith("SKILL.md") for n in names))
        self.assertFalse([n for n in names if "hooks" in n or n.startswith((".claude", ".cursor", "install/"))])

    def _copy(self, tmp):
        root = Path(tmp) / "p"
        root.mkdir()
        for name in ("plugin.json", "mcp.json"):
            shutil.copy(b.ROOT / name, root / name)
        shutil.copytree(b.ROOT / "skills", root / "skills")
        return root

    def test_refuses_headers_missing_auth_and_hooks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self._copy(tmp)
            mcp = json.loads((root / "mcp.json").read_text())
            server = mcp["mcpServers"]["dreameros"]
            server["headers"] = {"Authorization": "Bearer x"}
            del server["extensions"]
            (root / "mcp.json").write_text(json.dumps(mcp))
            plugin = json.loads((root / "plugin.json").read_text())
            plugin["hooks"] = "./hooks.json"
            (root / "plugin.json").write_text(json.dumps(plugin))
            problems = " ".join(b.check(root))
        self.assertIn("headers", problems)
        self.assertIn("com.openai", problems)
        self.assertIn("hooks", problems)


if __name__ == "__main__":
    unittest.main()
