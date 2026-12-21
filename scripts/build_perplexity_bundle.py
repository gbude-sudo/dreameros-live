"""Build the DreamerOS plugin ZIP for Perplexity (Computer, the Mac app and the CLI).

Perplexity reads the portable Agent Plugins layout: plugin.json, an optional
mcp.json and skills/<name>/SKILL.md
(github.com/perplexityai/perplexity docs/extend/plugins.md, read 2026-12-21).
Its limits differ from the OpenAI directory, so it gets its own check:

- name: 1 to 64 lowercase letters, digits and single hyphens, not reserved
- description: at most 1,024 characters
- servers: streamable-http or sse, https URL, no headers, no ${...} in the URL
- at most 15 servers, 100 skills, 5,000 files, 20 MiB zipped and unzipped
- hooks are not supported, so none are packed

Perplexity finds the sign-in through the server's own OAuth discovery, so the
OpenAI-only "extensions" block is left out of the packed mcp.json.

This writes dist/dreameros-perplexity-<version>.zip and refuses to write a ZIP
that breaks a rule. Nothing is uploaded.

Usage: python scripts/build_perplexity_bundle.py [--out DIR] [--check]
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
RESERVED = {"user", "org", "project", "global", "space", "builtin"}
MAX_BYTES = 20 * 1024 * 1024
MAX_FILES = 5000
MAX_SKILLS = 100
MAX_SERVERS = 15
SERVER_FIELDS = ("type", "url")


def _packed_mcp(root: Path) -> dict:
    """mcp.json with only the fields Perplexity reads."""
    source = json.loads((root / "mcp.json").read_text(encoding="utf-8"))
    servers = {
        key: {field: server[field] for field in SERVER_FIELDS if field in server}
        for key, server in (source.get("mcpServers") or {}).items()
    }
    return {"$schema": source.get("$schema"), "mcpServers": servers}


def _members(root: Path) -> list[tuple[str, bytes]]:
    mcp = json.dumps(_packed_mcp(root), indent=2).encode("ascii") + b"\n"
    members = [("plugin.json", (root / "plugin.json").read_bytes()), ("mcp.json", mcp)]
    for path in sorted((root / "skills").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            members.append((path.relative_to(root).as_posix(), path.read_bytes()))
    return members


def check(root: Path = ROOT) -> list[str]:
    """Return every rule the bundle would break. Empty means it may be built."""
    problems: list[str] = []
    plugin = json.loads((root / "plugin.json").read_text(encoding="utf-8"))
    source = json.loads((root / "mcp.json").read_text(encoding="utf-8"))

    name = plugin.get("name", "")
    if not NAME_RE.match(name) or len(name) > 64:
        problems.append(f"plugin.json name {name!r} must be lowercase words joined by single hyphens, 64 chars at most")
    if name in RESERVED:
        problems.append(f"plugin.json name {name!r} is reserved by Perplexity")
    if len(plugin.get("description", "")) > 1024:
        problems.append("plugin.json description is over 1,024 characters")

    servers = source.get("mcpServers") or {}
    if not servers:
        problems.append("mcp.json has no server, so the skills could not reach DreamerOS")
    if len(servers) > MAX_SERVERS:
        problems.append(f"mcp.json holds {len(servers)} servers; the limit is {MAX_SERVERS}")
    for key, server in servers.items():
        if server.get("type") not in {"streamable-http", "sse"}:
            problems.append(f"server {key} type must be streamable-http or sse")
        if server.get("headers"):
            problems.append(f"server {key} has headers; Perplexity skips such a server")
        url = server.get("url", "")
        if not url.startswith("https://") or "${" in url:
            problems.append(f"server {key} url must be a fixed https address")

    skills = [p for p in (root / "skills").iterdir() if (p / "SKILL.md").is_file()]
    if not skills:
        problems.append("skills/ has no SKILL.md files")
    if len(skills) > MAX_SKILLS:
        problems.append(f"skills/ holds {len(skills)} skills; the limit is {MAX_SKILLS}")

    members = _members(root)
    if len(members) > MAX_FILES:
        problems.append(f"{len(members)} files; the limit is {MAX_FILES}")
    if sum(len(data) for _, data in members) > MAX_BYTES:
        problems.append("unzipped contents are over 20 MiB")
    return problems


def build(out_dir: Path, root: Path = ROOT) -> Path:
    problems = check(root)
    if problems:
        raise SystemExit("Bundle refused:\n- " + "\n- ".join(problems))
    version = json.loads((root / "plugin.json").read_text(encoding="utf-8"))["version"]
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"dreameros-perplexity-{version}.zip"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arc, data in _members(root):
            info = zipfile.ZipInfo(arc, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, data)
    if target.stat().st_size > MAX_BYTES:
        target.unlink()
        raise SystemExit("Bundle refused:\n- the ZIP is over 20 MiB")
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
