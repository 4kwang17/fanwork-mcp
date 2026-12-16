"""End-to-end: start the server over stdio with the official SDK client, list tools,
call check_use_case with rendering, and check the PNG with ffprobe."""

import json
import shutil
import subprocess
import sys

import anyio
import pytest
from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

EXPECTED_TOOLS = {"list_ips", "get_guideline", "check_use_case", "refresh_guideline",
                  "search_character", "character_resources", "tag_info", "compare_ips"}


@pytest.mark.skipif(shutil.which("ffprobe") is None, reason="ffprobe not installed")
def test_stdio_check_use_case_renders_png(tmp_path):
    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "fanwork_mcp.server"],
                                       env={"FANWORK_CACHE_DIR": str(tmp_path / "cache")})
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = {t.name for t in (await session.list_tools()).tools}
                assert EXPECTED_TOOLS <= tools
                result = await session.call_tool("check_use_case", {
                    "ip_or_character": "blue_archive",
                    "activities": ["monetized_shorts", "ai_voice_clone"],
                    "render": True,
                    "output_dir": str(tmp_path / "out"),
                })
                return result

    result = anyio.run(run)
    assert not result.is_error
    report = json.loads(result.content[0].text)
    assert {r["region"] for r in report["regions"]} == {"JP", "KR / GLOBAL"}
    assert "Not legal advice" in report["disclaimer"]
    assert any(c.type == "image" for c in result.content)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,width",
                            "-of", "json", report["rendered"]["png"]], capture_output=True, text=True, check=True)
    stream = json.loads(probe.stdout)["streams"][0]
    assert stream["codec_name"] == "png" and stream["width"] >= 1180
