"""End-to-end MCP protocol tests (without an LLM). Run: python test_mcp.py"""

import asyncio
import json
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

SERVER = Path(__file__).resolve().parent / "mcp_server.py"
EXPECTED = {"get_current_weather", "get_weather_forecast"}


def display_result(result):
    if result.structured_content is not None:
        data = result.structured_content
        print(json.dumps(data, indent=2, ensure_ascii=False, default=str))
        return data
    texts = [block.text for block in result.content if getattr(block, "type", None) == "text"]
    for text in texts:
        print(text)
    if texts:
        try:
            return json.loads(texts[0])
        except json.JSONDecodeError:
            return texts[0]
    return None


async def main():
    if not SERVER.is_file():
        raise FileNotFoundError(f"Missing MCP server: {SERVER}")

    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    print("=== MCP Protocol Test (No LLM) ===", flush=True)
    print(f"Server: {SERVER}", flush=True)
    async with Client(params) as client:
        print("[PASS] MCP stdio connection established", flush=True)
        tools_response = await client.list_tools()
        tools = {tool.name: tool for tool in tools_response.tools}
        print("\n[MCP] tools/list results:", flush=True)
        for tool in tools.values():
            print(f"  - {tool.name}: {tool.description}")
            print(f"    input_schema: {json.dumps(tool.input_schema, ensure_ascii=False)}")
        missing = EXPECTED - tools.keys()
        if missing:
            raise AssertionError(f"Missing tools: {sorted(missing)}")
        print("[PASS] Both required tools discovered", flush=True)

        calls = [
            ("get_current_weather", {"city": "Bloomington, Indiana"}),
            ("get_weather_forecast", {"city": "Bloomington, Indiana", "days": 3}),
        ]
        for name, arguments in calls:
            print(f"\n[MCP] tools/call: {name}", flush=True)
            print(f"[MCP] arguments: {json.dumps(arguments)}", flush=True)
            result = await client.call_tool(name, arguments, read_timeout_seconds=45)
            print(f"[MCP] is_error: {result.is_error}", flush=True)
            print("[MCP] result:", flush=True)
            data = display_result(result)
            if result.is_error:
                raise RuntimeError(f"MCP tool returned an error: {name}")
            if not data:
                raise AssertionError(f"Empty result from {name}")
            if name == "get_current_weather":
                if isinstance(data, dict) and "temperature_c" not in data:
                    raise AssertionError("Missing temperature_c in current weather result")
            else:
                if isinstance(data, dict) and "forecast" not in data:
                    raise AssertionError("Missing forecast in forecast result")
            print(f"[PASS] {name}", flush=True)

    print("\n=== ALL PHASE 4 TESTS PASSED ===", flush=True)
    print("NOTE: This does not verify Gemini or LLM tool calling.", flush=True)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print(f"\n[FAIL] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
