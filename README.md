# Opportunity Copilot — End-to-End MCP AI Agent & Application Tracker

**Opportunity Copilot** is a local-first AI assistant built on the **Model Context Protocol (MCP)** and **Google Gemini**. It helps students and early-career applicants discover scholarships, internships, jobs, and fellowships, semantically rank them against a local CV, summarize public GitHub profiles, and manage applications in a local SQLite tracker.

### Key Engineering Highlights

- **End-to-End MCP Architecture:** Custom Python MCP server (`stdio` + authenticated `Streamable HTTP`) and custom Gemini MCP client with automatic schema translation, concurrent read-only tool execution, and multi-model fallback.
- **Human-in-the-Loop Safety:** Mutating actions (`save_opportunity`, `update_status`) are intercepted and require explicit user approval before writing to SQLite.
- **Security & Guardrails:** SSRF protection and `<untrusted_content>` prompt-injection isolation for web fetching, constant-time bearer token auth (`MCP_AUTH_TOKEN`) for HTTP transport, and path-traversal-restricted CV access.
- **Local Semantic Matching:** Offline CV-to-opportunity ranking and match explanation powered by `sentence-transformers` and `numpy`.
- **Interactive Web UI & CLI:** Streamlit dashboard with CV upload, pipeline charts, filterable opportunity tables, and approval cards, plus a CLI agent and offline multi-tool recovery demo.

## Architecture

```mermaid
flowchart LR
    subgraph Client["MCP Host / Client"]
        UI["Streamlit Web UI<br/>(client/web.py)"]
        CLI["CLI Agent<br/>(client/agent.py)"]
        LLM["Gemini Adapter<br/>(client/llm.py)"]
        UI <--> LLM
        CLI <--> LLM
    end

    subgraph Transport["MCP Transport"]
        STDIO["stdio (local default)"]
        HTTP["Streamable HTTP<br/>(Bearer Auth)"]
    end

    subgraph Server["MCP Server (server/main.py)"]
        TOOLS["11 Typed Tools +<br/>Resource + Prompt"]
        DB["SQLite Tracker<br/>(server/db.py)"]
        WEB["DuckDuckGo & HTTP<br/>SSRF-safe (server/web.py)"]
        GH["GitHub API<br/>(server/github.py)"]
        MATCH["CV & Semantic Match<br/>(server/cv.py, matching.py)"]
        TOOLS --> DB
        TOOLS --> WEB
        TOOLS --> GH
        TOOLS --> MATCH
    end

    Client <--> STDIO <--> Server
    Client <--> HTTP <--> Server
```

## Resources

1. **SQLite** (`data/copilot.db`) stores opportunities and status history.
2. **Public web search and pages** use DuckDuckGo and HTTP(S), with SSRF and prompt
   injection defenses.
3. **GitHub's public API** provides profile and repository summaries.
4. **Local CV files** in `data/cv/` provide matching context.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` in `.env`. `GITHUB_TOKEN` is optional but helps avoid anonymous
GitHub rate limits. Set `MCP_AUTH_TOKEN` to a long random value before using
Streamable HTTP. Never commit `.env` or API keys.

Put a text, Markdown, or text-based PDF CV in `data/cv/`. The checked-in
`sample_cv.md` is safe demo data.

## Run and inspect

### Browser interface

Install the dependencies, then start the local browser UI:

```powershell
streamlit run client/web.py
```

Open the local URL Streamlit prints (usually `http://localhost:8501`). By default,
the UI launches and connects to the local `stdio` MCP server using `GEMINI_API_KEY`
from `.env` (set `MCP_TRANSPORT=streamable-http` and `MCP_AUTH_TOKEN` to connect to
an external HTTP server instead). It includes:

- **Copilot Chat** with one-click starter prompts and live MCP tool progress
- **Human-in-the-Loop Approval** cards before `save_opportunity` or `update_status`
- **CV Upload** in the sidebar (`.txt`, `.md`, or text-based `.pdf`)
- **Application Tracker** tab with pipeline KPIs, stage/category charts, filterable
  tables, and upcoming deadlines

The server uses stdio by default and logs to stderr, so stdout remains valid MCP
transport:

```powershell
python -m server.main
```

To use the Streamable HTTP transport, start the server in one terminal:

```powershell
python -m server.main --transport streamable-http --host 127.0.0.1 --port 8000
```

The MCP endpoint is then available at `http://127.0.0.1:8000/mcp` and requires
an Authorization bearer token matching `MCP_AUTH_TOKEN`. The server fails closed
when the token is missing, compares it in constant time, and never logs token
values. Stdio remains local-only and does not use HTTP authentication. For
anything beyond localhost, terminate TLS at a trusted reverse proxy and rotate
the token regularly; do not expose this demo directly over plain HTTP.

In MCP Inspector, configure Streamable HTTP for this URL and add the same bearer
token in its authentication/header field. A missing or invalid token returns 401.
The custom
Gemini client currently starts the local stdio server directly:

```powershell
python -m client.agent "Which saved opportunities should I apply to first?"
```

The client can also connect to an already-running Streamable HTTP server:

```powershell
$env:MCP_AUTH_TOKEN = "your-long-random-token"
python -m client.agent --transport streamable-http `
  --url http://127.0.0.1:8000/mcp `
  "Which saved opportunities should I apply to first?"
```

Use `--transport stdio` (the default) or `--transport streamable-http`. The
HTTP token is read from `MCP_AUTH_TOKEN` and is never accepted as a command-line
argument.

Use MCP Inspector to inspect either transport:

```powershell
npx @modelcontextprotocol/inspector python -m server.main
```

The agent can execute multiple read-only MCP tools concurrently when Gemini returns
a batch of calls. Write operations such as `save_opportunity` remain serialized and
require explicit approval. This supports workflows such as searching for several
opportunities, reading the strongest candidates, and saving the selected result.

The client asks for explicit approval before every `save_opportunity` or
`update_status` call. A denied write is returned to Gemini as a normal result so it
does not silently retry it.

## Tools

| Tool | Example purpose |
| --- | --- |
| `save_opportunity` | Save a validated scholarship, internship, job, or fellowship |
| `list_saved_opportunities` | Filter and list tracked opportunities |
| `web_search_opportunities` | Find new public opportunities |
| `fetch_page_text` | Read details from a public result |
| `read_cv` | Read a CV file from the restricted CV folder |
| `summarize_github_profile` | Summarize a public GitHub profile |
| `rank_opportunities` | Rank saved items against the CV |
| `explain_match` | Explain a CV/opportunity match |
| `update_status` | Move an item through the application pipeline |
| `pipeline_stats` | Show counts by stage and category |
| `upcoming_deadlines` | List saved deadlines in the next 1–90 days |

Every tool validates inputs. Validation, network, duplicate, and missing-record
failures are returned as MCP errors or error-shaped tool results, allowing Gemini
to explain the problem or recover.

## MCP resource and prompt

The server also exposes:

- Resource `opportunity://tracker`, a read-only text snapshot of saved opportunities
- Prompt `review-opportunities`, which asks an MCP host to summarize the tracker,
  deadlines, and next actions without mutating data

These can be inspected with MCP Inspector after connecting to either stdio or
Streamable HTTP.

Example tool arguments:

```json
{"name": "web_search_opportunities",
 "arguments": {"query": "machine learning internship Africa 2026", "max_results": 3}}
```

```json
{"name": "list_saved_opportunities",
 "arguments": {"status": "saved", "limit": 10}}
```

## Demo: multiple tools and failure recovery

The repeatable demo uses two tracker tools, intentionally makes one invalid tracker
call, and continues with a third tool after the error:

```powershell
python -m client.demo
```

The demo uses the local stdio server and does not need a Gemini key or network
access. The interactive Gemini agent supports the same multi-tool and recovery
pattern for live opportunity searches.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Project layout

- `server/main.py` - MCP server and tool definitions
- `server/db.py`, `server/web.py`, `server/github.py`, `server/cv.py` - resources
- `client/agent.py` - custom MCP + Gemini agent loop and save approval
- `client/llm.py` - Gemini adapter, schema handling, retries, and model fallback
- `tests/` - validation and resource unit tests
