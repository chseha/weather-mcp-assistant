"""Gemini function-calling bridge to a local MCP stdio weather server.

Run: python mcp_client.py
Requires GEMINI_API_KEY in .env; never commit that file.
"""

import asyncio
import json
import os
import sys
import traceback
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from mcp import Client, StdioServerParameters

ROOT = Path(__file__).resolve().parent
SERVER = ROOT / "mcp_server.py"
DEFAULT_PROMPT = (
    "What is the current weather in Bloomington, Indiana, and what is the "
    "forecast for the next three days? Based on the data, should I bring an umbrella? "
    "Use both weather tools before answering."
)
MAX_TOOL_ROUNDS = 5


def log(label: str, data: Any) -> None:
    print(f"\n[{label}]", flush=True)
    if isinstance(data, (dict, list)):
        print(json.dumps(data, ensure_ascii=False, indent=2, default=str), flush=True)
    else:
        print(data, flush=True)


def unpack_tool_result(result: Any) -> Any:
    if result.structured_content is not None:
        return result.structured_content
    texts = [part.text for part in result.content if getattr(part, "type", None) == "text"]
    if not texts:
        return {"message": "Tool returned no text content"}
    try:
        return json.loads(texts[0])
    except (ValueError, TypeError):
        return {"text": "\n".join(texts)}


async def main() -> None:
    load_dotenv(ROOT / ".env")
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Missing GEMINI_API_KEY. Copy .env.example to .env and set your key.")
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    prompt = " ".join(sys.argv[1:]).strip() or DEFAULT_PROMPT
    if not SERVER.is_file():
        raise FileNotFoundError(f"MCP server not found: {SERVER}")

    print("=== Weather MCP Assistant: Gemini + MCP ===", flush=True)
    log("USER PROMPT", prompt)
    log("LLM MODEL", model)
    llm = genai.Client(api_key=api_key)
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])

    try:
        async with Client(params) as mcp_client:
            log("MCP", "stdio connection established")
            response = await mcp_client.list_tools()
            tools = response.tools
            available = {tool.name for tool in tools}
            required = {"get_current_weather", "get_weather_forecast"}
            if not required.issubset(available):
                raise RuntimeError(f"Missing required MCP tools: {sorted(required - available)}")
            for tool in tools:
                log("MCP TOOL DISCOVERED", {
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.input_schema,
                })

            declarations = [
                types.FunctionDeclaration(
                    name=tool.name,
                    description=tool.description or "",
                    parameters_json_schema=tool.input_schema,
                )
                for tool in tools
            ]
            config = types.GenerateContentConfig(
                tools=[types.Tool(function_declarations=declarations)],
                system_instruction=(
                    "You are a weather assistant. Use the provided weather tools to obtain "
                    "data rather than inventing conditions. For requests about current "
                    "weather and a forecast, call both tools. Quote measurements and "
                    "dates from the tool results. If a tool fails, say so."
                ),
                temperature=0,
            )
            contents: list[types.Content] = [
                types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
            ]
            called_names: list[str] = []
            for round_number in range(1, MAX_TOOL_ROUNDS + 1):
                log("LLM REQUEST", f"Round {round_number}")
                reply = llm.models.generate_content(
                    model=model, contents=contents, config=config
                )
                if not reply.candidates or not reply.candidates[0].content:
                    raise RuntimeError("Gemini returned no usable candidate content")
                model_content = reply.candidates[0].content
                function_calls = [
                    part.function_call
                    for part in (model_content.parts or [])
                    if part.function_call is not None
                ]
                contents.append(model_content)
                if not function_calls:
                    final_text = reply.text or ""
                    log("FINAL LLM RESPONSE", final_text or "(No text response)")
                    log("MCP TOOLS EXECUTED", called_names)
                    if not called_names:
                        print("[WARNING] Gemini did not request any MCP tool.", flush=True)
                    elif not required.issubset(set(called_names)):
                        print("[WARNING] Not both required tools were invoked.", flush=True)
                    else:
                        print("[PASS] Gemini invoked both custom MCP tools.", flush=True)
                    return

                tool_response_parts = []
                for call in function_calls:
                    name = call.name or ""
                    args = dict(call.args or {})
                    log("LLM SELECTED TOOL", name)
                    log("LLM ARGUMENTS", args)
                    if name not in available:
                        data = {"error": f"Unknown tool requested: {name}"}
                    else:
                        result = await mcp_client.call_tool(
                            name, args, read_timeout_seconds=45
                        )
                        data = unpack_tool_result(result)
                        log("MCP TOOL RESULT", {"tool": name, "is_error": result.is_error, "data": data})
                        called_names.append(name)
                        if result.is_error:
                            data = {"error": data}
                    tool_response_parts.append(
                        types.Part.from_function_response(name=name, response={"result": data})
                    )
                contents.append(types.Content(role="user", parts=tool_response_parts))
            raise RuntimeError(f"Stopped after {MAX_TOOL_ROUNDS} tool rounds without a final answer")
    finally:
        llm.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print(f"\n[FAIL] {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        print("\n[DIAGNOSTIC TRACEBACK]", file=sys.stderr, flush=True)
        traceback.print_exception(exc, file=sys.stderr)
        print("\n[DIAGNOSTIC NOTE] Do not share .env or API keys.", file=sys.stderr, flush=True)
        sys.exit(1)
