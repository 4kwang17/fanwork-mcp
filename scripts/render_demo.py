"""Produce docs/demo-report.png through a real MCP stdio call (the same call shown in the README).

    uv run python scripts/render_demo.py
"""

import json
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


async def main() -> None:
    out = Path(tempfile.mkdtemp(prefix="fanwork-demo-"))
    params = StdioServerParameters(command=sys.executable, args=["-m", "fanwork_mcp.server"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool("check_use_case", {**CALL, "output_dir": str(out)})
    report = json.loads(result.content[0].text)
    (ROOT / "docs").mkdir(exist_ok=True)
    shutil.copy(report["rendered"]["png"], ROOT / "docs" / "demo-report.png")
    report.pop("rendered")
    (ROOT / "docs" / "demo-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    shutil.rmtree(out)
    print("overall:", report["overall_verdict"], "| regions:", [(r["region"], r["verdict"]) for r in report["regions"]])


if __name__ == "__main__":
    anyio.run(main)
