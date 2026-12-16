"""Produce docs/demo-report.png through a real MCP stdio call (the same call shown in the README).

    uv run python scripts/render_demo.py                  # writes docs/demo-report.{png,json}
    uv run python scripts/render_demo.py --out renders/   # anywhere else, e.g. to compare renders

The SDK's stdio_client starts the server with only a few safe variables (HOME, PATH, ...), so
FANWORK_CACHE_DIR and FANWORK_CHROME are passed to the subprocess explicitly (FANWORK_TODAY too,
for a date pin; nothing on this branch reads it).
"""

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

import anyio
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

ROOT = Path(__file__).resolve().parents[1]
CALL = {
    "ip_or_character": "Hoshino",
    "activities": ["monetized_shorts", "ai_voice_clone", "uses_official_voice"],
    "render": True,
}
FORWARD_ENV = ("FANWORK_TODAY", "FANWORK_CACHE_DIR", "FANWORK_CHROME")


def server_env() -> dict[str, str]:
    return {k: os.environ[k] for k in FORWARD_ENV if os.environ.get(k)}


async def main(dest: Path) -> None:
    out = Path(tempfile.mkdtemp(prefix="fanwork-demo-"))
    params = StdioServerParameters(command=sys.executable, args=["-m", "fanwork_mcp.server"], env=server_env())
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("check_use_case", {**CALL, "output_dir": str(out)})
    report = json.loads(result.content[0].text)
    dest.mkdir(parents=True, exist_ok=True)
    shutil.copy(report["rendered"]["png"], dest / "demo-report.png")
    report.pop("rendered")
    (dest / "demo-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    shutil.rmtree(out)
    print("overall:", report["overall_verdict"], "| regions:", [(r["region"], r["verdict"]) for r in report["regions"]])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "docs", help="folder for demo-report.png/.json (default: docs/)")
    anyio.run(main, ap.parse_args().out)
