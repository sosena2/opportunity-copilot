# Opportunity Copilot Presentation Commands

## 1. Open the project

```powershell
Set-Location "C:\Users\HP EliteBook\Desktop\my-projects\opportunity-copilot"
.\.venv\Scripts\Activate.ps1
```

If needed:

```powershell
pip install -r requirements.txt
```

Confirm `.env` contains:

```env
GEMINI_API_KEY=your-gemini-key
MCP_AUTH_TOKEN=your-generated-token
```

## 2. Start the authenticated MCP server

In Terminal 1:

```powershell
python -m server.main `
  --transport streamable-http `
  --host 127.0.0.1 `
  --port 8000
```

Endpoint:

```text
http://127.0.0.1:8000/mcp
```

Keep this terminal running.

## 3. Connect MCP Inspector

In Terminal 2:

```powershell
npx @modelcontextprotocol/inspector
```

Configure Inspector:

```text
Transport: Streamable HTTP
URL: http://127.0.0.1:8000/mcp
Connection: Via Proxy
Authorization: Bearer <your-MCP_AUTH_TOKEN>
```

Show:

1. Discovered tools.
2. `pipeline_stats`.
3. `list_saved_opportunities`.
4. `web_search_opportunities`.
5. An invalid call and its detailed error.
6. `save_opportunity` with explicit approval.

Example arguments:

```json
{
  "status": "saved",
  "limit": 10
}
```

```json
{
  "query": "machine learning internship Africa 2026",
  "max_results": 3
}
```

## 4. Run the offline MCP client demo

In Terminal 3:

```powershell
python -m client.demo
```

This demonstrates stdio MCP connection, multiple tool calls, detailed error
recovery, and continuation after a failed call.

## 5. Run the Gemini client

One-shot request:

```powershell
python -m client.agent "Which saved opportunities should I apply to first?"
```

Interactive mode:

```powershell
python -m client.agent
```

Try:

```text
Find three machine learning internships in Africa.
Compare my CV with my saved opportunities.
Show me opportunities with approaching deadlines.
Save this opportunity to my tracker.
```

The final request requires explicit approval before writing data.

Useful commands:

```text
/tools
/reset
/quit
```

## 6. Run tests

```powershell
python -m pytest -q
```

Expected result:

```text
63 passed
```
