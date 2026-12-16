"""Build the DreamerOS plugin ZIP for OpenAI's plugin directory (ChatGPT and Codex).

The portable layout OpenAI reads is plugin.json, mcp.json and skills/ at the
plugin root, with optional assets/ (developers.openai.com/plugins/build/plugins).
A public submission cannot carry hooks, app references, API keys, fixed bearer
tokens or non-empty server headers, and needs extensions["com.openai"].auth on
the remote server (developers.openai.com/plugins/deploy/submission).

This script copies only those files, checks the rules above, and writes
dist/dreameros-openai-<version>.zip. It refuses to write a ZIP that breaks a
rule and says which one. Nothing is uploaded.

Usage: python scripts/build_openai_bundle.py [--out DIR]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ICON = ROOT / ".claude-plugin" / "icon.png"


def _png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("icon is not a PNG")
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def check(root: Path = ROOT) -> list[str]:
    """Return every rule the bundle would break. Empty means it may be built."""
    problems: list[str] = []
    plugin = json.loads((root / "plugin.json").read_text(encoding="utf-8"))
    mcp = json.loads((root / "mcp.json").read_text(encoding="utf-8"))

    name = plugin.get("name", "")
    if not NAME_RE.match(name) or len(name) > 64:
        problems.append(f"plugin.json name {name!r} must be lowercase words joined by single hyphens, 64 chars at most")
    for field in ("version", "description"):
        if not plugin.get(field):
            problems.append(f"plugin.json has no {field}")
    for banned in ("hooks", "apps"):
        if banned in plugin:
            problems.append(f"plugin.json names {banned}; a public submission cannot carry them")

    servers = mcp.get("mcpServers") or {}
    if len(servers) != 1:
        problems.append(f"mcp.json must hold exactly one server, found {len(servers)}")
    for key, server in servers.items():
        if server.get("headers"):
            problems.append(f"server {key} has headers; public submissions allow none")
        url = server.get("url", "")
        if not url.startswith("https://"):
            problems.append(f"server {key} url must be https")
        auth = (server.get("extensions") or {}).get("com.openai", {}).get("auth")
        if not isinstance(auth, dict):
            problems.append(f"server {key} has no extensions['com.openai'].auth")
            continue
        if auth.get("type") in {"oauth", "mixed"}:
            for field in ("authorizationUrl", "tokenUrl"):
                if not str(auth.get(field, "")).startswith("https://"):
                    problems.append(f"server {key} auth.{field} must be an https URL")
            mode = (auth.get("client") or {}).get("mode")
            if mode not in {"provided", "dcr", "cimd"}:
                problems.append(f"server {key} auth.client.mode must be provided, dcr or cimd")
            if mode == "dcr" and not str(auth.get("registrationUrl", "")).startswith("https://"):
                problems.append(f"server {key} dcr needs an https registrationUrl")

    skills = sorted(p for p in (root / "skills").iterdir() if (p / "SKILL.md").is_file())
    if not skills:
        problems.append("skills/ has no SKILL.md files")
    if (root / "hooks").exists():
        problems.append("a hooks/ folder sits at the plugin root")

    icon = root / ".claude-plugin" / "icon.png"
    if icon.is_file():
        width, height = _png_size(icon)
        if width != height or width < 48 or icon.stat().st_size > 5 * 1024 * 1024:
            problems.append(f"icon must be square, at least 48 px and at most 5 MiB; it is {width}x{height}")
    return problems


def build(out_dir: Path, root: Path = ROOT) -> Path:
    problems = check(root)
    if problems:
        raise SystemExit("Bundle refused:\n- " + "\n- ".join(problems))
    version = json.loads((root / "plugin.json").read_text(encoding="utf-8"))["version"]
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"dreameros-openai-{version}.zip"
    files: list[tuple[Path, str]] = [(root / "plugin.json", "plugin.json"), (root / "mcp.json", "mcp.json")]
    for path in sorted((root / "skills").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            files.append((path, path.relative_to(root).as_posix()))
    icon = root / ".claude-plugin" / "icon.png"
    if icon.is_file():
        files.append((icon, "assets/icon.png"))
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path, arc in files:
            info = zipfile.ZipInfo(arc, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, path.read_bytes())
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "dist"))
    parser.add_argument("--check", action="store_true", help="only check the rules")
    args = parser.parse_args(argv)
    if args.check:
        problems = check()
        print("OK" if not problems else "\n".join(problems))
        return 0 if not problems else 1
    target = build(Path(args.out))
    with zipfile.ZipFile(target) as zf:
        names = zf.namelist()
    print(f"{target} ({target.stat().st_size} bytes, {len(names)} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
