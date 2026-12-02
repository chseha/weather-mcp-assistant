# Weather MCP Assistant (Homework 3, Question 2 - 3)

A local Python MCP server exposes two weather tools backed by Open-Meteo. A separate Python MCP client discovers and invokes these tools over **stdio**, while Google's Gemini API selects the tools using function calling and writes the final answer.

## Requirements

- Windows, Python 3.11+
- Python MCP SDK 2.3.0
- Google Gen AI SDK 3.6.1
- Internet access for Open-Meteo and Gemini
- Gemini API key and access to a model with function calling
- No GPU or CUDA required

## Files

- `mcp_server.py`: MCP server, weather API calls, and tool definitions
- `test_mcp.py`: direct MCP discovery and execution tests (no LLM)
- `mcp_client.py`: Gemini-to-MCP function-calling bridge with terminal logs
- `.env.example`: configuration template; copy to `.env`
- `.gitignore`: excludes `.env` and `.venv`
- `requirements.txt`: pinned package versions used in development

## Setup (PowerShell)

Extract these files **directly** into `C:\Users\juchi\weather-mcp-assistant` next to the existing `.venv` directory. Do not copy or overwrite `.venv`.

```powershell
cd "$HOME\weather-mcp-assistant"
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

In `.env`, replace `replace_with_your_api_key` with your Gemini API key. Never share or commit `.env`.

`GEMINI_MODEL` defaults to `gemini-2.5-flash` **as a candidate only**. Its availability, function-calling support, free-tier eligibility, and quota must be checked in your own Google AI Studio project. Change `GEMINI_MODEL` if necessary.

## Verify the MCP server independently

```powershell
python test_mcp.py
```

Expected: `=== ALL PHASE 4 TESTS PASSED ===` (actual weather values will vary).

## Run Gemini + MCP

```powershell
python mcp_client.py
```

Optional custom prompt:

```powershell
python mcp_client.py "What is the current weather in Bloomington, Indiana, and the forecast for the next three days? Use both tools."
```

The client starts the MCP server automatically. **Do not run `python mcp_server.py` in another terminal first.**

Inspect terminal logs for `MCP TOOL DISCOVERED`, `LLM SELECTED TOOL`, `LLM ARGUMENTS`, `MCP TOOL RESULT`, and `FINAL LLM RESPONSE`. Only a real execution showing these events is valid screenshot evidence.

## How it works

1. `Client(StdioServerParameters(...))` starts `mcp_server.py` as a child process.
2. MCP `tools/list` returns names, descriptions, and JSON input schemas.
3. The bridge presents those definitions to Gemini as function declarations.
4. Gemini returns function calls; the bridge executes MCP `tools/call`.
5. The bridge sends tool results back as Gemini function responses.
6. Gemini generates a final answer based on those results.

The model never directly executes Python or communicates with Open-Meteo. The host bridge performs the execution.

## Troubleshooting

- `Missing GEMINI_API_KEY`: ensure `.env` exists next to `mcp_client.py`.
- `404` or model not found: choose an available function-calling model and update `GEMINI_MODEL`.
- `429` or quota errors: check Google AI Studio project quota/free-tier availability; retry later if appropriate.
- MCP tool errors: run `python test_mcp.py` to isolate the weather server from Gemini.
- Never paste an API key into an issue, screenshot, or GitHub repository.

## References

- MCP documentation: https://modelcontextprotocol.io/
- Python MCP SDK: https://github.com/modelcontextprotocol/python-sdk
- Gemini function calling: https://ai.google.dev/gemini-api/docs/function-calling
- Gemini pricing: https://ai.google.dev/gemini-api/docs/pricing
- Open-Meteo API: https://open-meteo.com/en/docs
