# Opportunity Copilot: complete project summary

This document explains the project as it exists in the repository: its purpose,
requirements, architecture, runtime flows, security boundaries, data model,
commands, and the responsibility of each source file.

## 1. What the project is

Opportunity Copilot is a local-first AI assistant for students and early-career
applicants. It helps a user:

- find scholarships, internships, jobs, and fellowships;
- read public opportunity pages;
- compare saved opportunities with a local CV;
- summarize a public GitHub profile;
- save opportunities in a personal application tracker;
- move applications through a status pipeline;
- inspect deadlines and application statistics.

The project is also an end-to-end Model Context Protocol (MCP) demonstration:

1. A Python MCP server exposes typed tools, a resource, and a prompt.
2. A custom Python client discovers the server's tools.
3. The client converts MCP tool schemas into Gemini function declarations.
4. Gemini selects tools and supplies arguments.
5. The client executes those calls through MCP.
6. Tool results are sent back to Gemini for the final response.

The system is local-first: the tracker and CV stay on the local machine. Network
access is used only for public web search/pages, the public GitHub API, and the
Gemini API when the AI client is used.

## 2. Requirements and dependencies

### Runtime requirements

- Python with a virtual environment.
- Internet access for:
  - DuckDuckGo opportunity search;
  - public opportunity pages;
  - public GitHub profile summaries;
  - Gemini requests when using the AI client.
- A Gemini API key for `client.agent` or other Gemini-driven flows.
- An `MCP_AUTH_TOKEN` for the authenticated Streamable HTTP transport.
- A local CV file in `data/cv/` when using CV reading, ranking, or match
  explanation.

### Python packages

The dependencies are listed in `requirements.txt`:

| Package | Purpose |
| --- | --- |
| `mcp` | MCP server and client protocol implementation |
| `httpx` | HTTP requests to public pages and GitHub |
| `python-dotenv` | Loads `.env` configuration |
| `google-genai` | Gemini API client |
| `sentence-transformers` | Local semantic embeddings for CV matching |
| `pytest` | Automated tests |
| `ddgs` | DuckDuckGo search integration |
| `pypdf` | Text extraction from PDF CVs |
| `numpy` | Vector operations and embedding calculations |

### Environment variables

`.env.example` documents these settings:

| Variable | Purpose |
| --- | --- |
| `LLM_PROVIDER` | Provider label; currently configured for Gemini |
| `GEMINI_API_KEY` | Required by the Gemini client |
| `GEMINI_MODEL` | Primary Gemini model |
| `GEMINI_FALLBACK_MODELS` | Comma-separated fallback models |
| `GITHUB_TOKEN` | Optional token for higher GitHub API rate limits |
| `MCP_AUTH_TOKEN` | Required bearer token for Streamable HTTP |
| `DB_PATH` | Optional SQLite database path; defaults to `data/copilot.db` |
| `CV_DIR` | Optional CV directory; defaults to `data/cv` |
| `EMBED_MODEL` | Optional sentence-transformers model |

Never commit `.env`, API keys, private CVs, or local database files.

## 3. Installation and setup

From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `GEMINI_API_KEY` in `.env`. `GITHUB_TOKEN` is optional.

Put a text, Markdown, or text-based PDF CV in `data/cv/`. The checked-in
`data/cv/sample_cv.md` is safe demo data. Other CV files are ignored by Git.

The server initializes the SQLite schema automatically on startup.

## 4. Architecture overview

```text
User
 |
 +--> client/agent.py --------------------+
 |       Gemini conversation loop          |
 |       tool discovery and approvals      |
 |                                         |
 |       stdio MCP session                 | optional Streamable HTTP
 |                                         v
 +----------------------------------> server/main.py
                                           |
                    +----------------------+----------------------+
                    |                      |                      |
                 server/db.py          server/web.py          server/github.py
                    |                      |                      |
              data/copilot.db       DuckDuckGo + pages       GitHub API
                    |
              status history

                    +----------------------+----------------------+
                    |                      |
              server/cv.py          server/matching.py
                    |                      |
                data/cv/        server/embeddings.py
```

### Main architectural layers

#### MCP server layer

`server/main.py` owns the MCP server instance and exposes the public tool,
resource, and prompt API. It validates tool arguments before delegating to
specialized modules.

#### Resource/service layer

- `server/db.py` owns SQLite persistence.
- `server/web.py` owns search and public page fetching.
- `server/github.py` owns public GitHub API access.
- `server/cv.py` owns restricted CV file access.
- `server/embeddings.py` owns semantic vector generation.
- `server/matching.py` owns ranking and match explanations.
- `server/validation.py` owns shared input validation.

#### AI client layer

`client/agent.py` is the MCP host and interactive agent loop. `client/llm.py`
adapts Gemini responses and function calls to the MCP tool loop. The client
can execute a batch of read-only calls concurrently while serializing write
operations that require user approval.

### HTTP authentication

Streamable HTTP is protected with a bearer token read from `MCP_AUTH_TOKEN`.
Requests without a valid token receive 401, token comparisons are constant-time,
and authentication logs contain no credential material. Stdio is intentionally
local-only. Use HTTPS/TLS through a reverse proxy for non-local deployments and
rotate the token by replacing the environment value and restarting the server.

#### Persistence layer

SQLite is stored at `data/copilot.db` by default. The database is local and
ignored by Git.

## 5. MCP server interface

The server name is `opportunity-copilot`.

### Tools

The server exposes 11 tools:

| Tool | Responsibility |
| --- | --- |
| `save_opportunity` | Validate and save a scholarship, internship, job, or fellowship |
| `list_saved_opportunities` | List saved records, optionally filtered by status/category |
| `web_search_opportunities` | Search DuckDuckGo for new opportunities |
| `fetch_page_text` | Fetch readable text from one public page |
| `read_cv` | Read a local `.txt`, `.md`, or `.pdf` CV |
| `summarize_github_profile` | Summarize public GitHub profile and repositories |
| `rank_opportunities` | Rank saved records against the CV |
| `explain_match` | Explain the fit between one opportunity and the CV |
| `update_status` | Move an opportunity through the application pipeline |
| `pipeline_stats` | Show counts by application stage and category |
| `upcoming_deadlines` | Show saved records due within 1–90 days |

Important behavior:

- `save_opportunity` and `update_status` are mutating tools.
- The AI client asks for explicit approval before either write operation.
- Duplicate opportunities are rejected using title and organization.
- Tool errors are returned to the client/model rather than silently ignored.
- Ranking scores are similarity scores from 0 to 1, not eligibility percentages.
- Ranking does not decide age, country, degree, or other eligibility rules.

### MCP resource

`opportunity://tracker` is a read-only text snapshot of up to 50 tracked
opportunities, including IDs, statuses, organizations, categories, deadlines,
and URLs.

### MCP prompt

`review-opportunities` provides a reusable prompt asking an MCP host to:

- review the tracker resource;
- summarize the application pipeline;
- highlight approaching deadlines;
- recommend the next two actions;
- avoid saving or updating anything without asking the user.

## 6. Transport modes

### Stdio transport

Stdio is the default and is intended for a local MCP host such as
`client.agent` or MCP Inspector:

```powershell
python -m server.main
```

The server must not print ordinary output to stdout in stdio mode because stdout
is the MCP message channel. Server logs go to stderr.

### Streamable HTTP transport

The server can expose the MCP endpoint over HTTP:

```powershell
python -m server.main `
  --transport streamable-http `
  --host 127.0.0.1 `
  --port 8000
```

The endpoint is:

```text
http://127.0.0.1:8000/mcp
```

The HTTP route expects MCP protocol requests and headers. A normal browser GET
may return `406`; that does not mean the MCP transport is broken. Use an MCP
client or Inspector to connect.

The command-line options are:

- `--transport`: `stdio` or `streamable-http`;
- `--host`: HTTP bind host, default `127.0.0.1`;
- `--port`: HTTP port, default `8000`;
- `streamable_http_path`: configured internally as `/mcp`.

## 7. Client architecture and multi-tool behavior

### `client/agent.py`

The agent:

1. starts `server.main` as a stdio subprocess;
2. creates an MCP session;
3. discovers the server tools;
4. creates a `GeminiLLM` with those schemas;
5. sends the user request to Gemini;
6. executes returned tool calls;
7. sends tool results back to Gemini;
8. repeats until Gemini returns a final answer.

The loop allows up to 12 model/tool rounds. This supports workflows such as:

1. search for several opportunities;
2. read multiple candidate pages;
3. select the strongest result;
4. ask for approval;
5. save the selected opportunity;
6. answer the user.

If Gemini returns multiple read-only calls in one response, they are executed
concurrently with `asyncio.gather`. Batches containing write calls are executed
serially so approval prompts and database mutations remain predictable.

The client caps returned tool text at 6,000 characters before sending it back to
the model.

### `client/llm.py`

The Gemini adapter:

- stores conversation history;
- preserves model content and tool-call turns;
- converts MCP JSON schemas into Gemini-compatible schemas;
- disables Gemini's automatic function calling because the client owns the loop;
- retries busy, overloaded, timeout, and rate-limit-like responses;
- switches to configured fallback models;
- raises explicit `LLMError` messages for missing keys, rejected requests, and
  empty model responses.

### `client/demo.py`

The demo does not require a Gemini key or network access. It demonstrates
multiple MCP calls and recovery:

1. calls `list_saved_opportunities`;
2. intentionally calls `update_status` with a nonexistent ID;
3. reports the expected tool error;
4. continues by calling `pipeline_stats`.

Run it with:

```powershell
python -m client.demo
```

### Approval behavior

The client asks for confirmation before `save_opportunity` and `update_status`.
A denial is returned to Gemini as a normal result with an instruction not to
retry silently.

## 8. Data model and persistence

`server/db.py` creates two SQLite tables.

### `opportunities`

| Column | Meaning |
| --- | --- |
| `id` | Auto-incrementing record ID |
| `title` | Opportunity name |
| `organization` | Provider or employer |
| `category` | Scholarship, internship, job, or fellowship |
| `deadline` | ISO date or empty string |
| `url` | Public opportunity URL or empty string |
| `description` | Notes and requirements |
| `status` | Current pipeline stage |
| `created_at` | Creation timestamp |

There is a unique constraint on `(title, organization)`.

### `status_history`

| Column | Meaning |
| --- | --- |
| `id` | History record ID |
| `opportunity_id` | Related opportunity |
| `status` | Status after the change |
| `changed_at` | Change timestamp |

The status pipeline is:

```text
saved -> applied -> interview -> accepted
                         \-> rejected
```

The implementation permits updating to any valid status, while every change is
recorded in `status_history`.

## 9. Security and trust boundaries

### Input validation

`server/validation.py` validates:

- allowed categories and statuses;
- required text and maximum lengths;
- real `YYYY-MM-DD` deadlines;
- integer limits;
- positive opportunity IDs;
- HTTP/HTTPS URLs only.

### SSRF protection

`server/web.py` rejects:

- localhost;
- `.local` and `.internal` hosts;
- private, loopback, link-local, and reserved IP addresses;
- redirects that resolve to non-public hosts;
- more than three redirects.

Page downloads are constrained by timeout, content-type allow-list, and a
1 MB body limit. Extracted text is capped at 8,000 characters.

### Prompt-injection defense

External search results, pages, and GitHub text are wrapped in
`<untrusted_content>` markers. Known instruction-like patterns generate a
warning and are explicitly marked as data that must not be followed.

### CV path protection

`server/cv.py` accepts only a filename, never an arbitrary path. It restricts
files to the configured CV directory and allows only `.txt`, `.md`, and `.pdf`.
It applies file-size, page-count, and extracted-text limits.

### Secrets

The GitHub token is read from the environment and is never included in the
outgoing header value shown in logs or summaries. API keys belong in `.env`,
which is ignored by Git.

## 10. Semantic matching

`server/embeddings.py` normally uses the configured
`sentence-transformers` model, defaulting to `intfloat/multilingual-e5-small`.
The server warms the model in a background thread during startup.

If the model is unavailable, the module falls back to a deterministic local
hashed-token vector. This keeps ranking usable without requiring the model to
finish downloading, although semantic quality is lower.

`server/matching.py`:

- combines opportunity title, organization, category, and description;
- embeds the CV and opportunities;
- ranks by vector dot product;
- extracts shared non-stopword terms;
- compares individual CV lines for `explain_match`.

Embeddings are cached in memory for the process lifetime.

## 11. External data flows

### Opportunity search

```text
User -> Gemini -> web_search_opportunities
     -> DuckDuckGo
     -> wrapped titles, links, snippets
     -> Gemini
```

### Page reading

```text
User/Gemini -> fetch_page_text
            -> validate URL and public host
            -> follow limited safe redirects
            -> download allowed HTML/text
            -> strip scripts/styles
            -> wrap as untrusted content
            -> Gemini
```

### GitHub summary

```text
username -> validate -> GitHub profile + up to 100 updated repositories
         -> ignore forks, count languages, select top repositories
         -> wrap external text -> Gemini
```

### CV matching

```text
CV file + saved opportunities
    -> restricted file read
    -> embedding or lexical fallback
    -> similarity ranking and explanation
```

## 12. File-by-file guide

### Root files

| File | Responsibility |
| --- | --- |
| `README.md` | Setup, commands, tool inventory, transport instructions, demo, and examples |
| `SUMMARY.md` | This complete architecture and implementation guide |
| `requirements.txt` | Python runtime and test dependencies |
| `.env.example` | Safe template for environment configuration |
| `.gitignore` | Excludes virtual environments, secrets, databases, caches, and private CVs |
| `check_llm.py` | Small Gemini model/connectivity check script |

### `server/`

| File | Responsibility |
| --- | --- |
| `server/__init__.py` | Marks `server` as a Python package |
| `server/main.py` | MCP server, 11 tools, resource, prompt, startup, and transport selection |
| `server/db.py` | SQLite schema, CRUD operations, status history, counts, and deadline queries |
| `server/errors.py` | Defines `InputError` for application-level tool failures |
| `server/validation.py` | Shared validation for text, category, status, dates, URLs, IDs, limits, and days |
| `server/web.py` | DuckDuckGo search, safe page fetching, HTML extraction, caching, SSRF, and injection defenses |
| `server/github.py` | Public GitHub API access, username validation, repository/language summary, and caching |
| `server/cv.py` | Safe CV discovery, filename/path checks, text/PDF extraction, and size limits |
| `server/embeddings.py` | Sentence-transformer loading, background warm-up, caching, and lexical fallback vectors |
| `server/matching.py` | Opportunity text construction, keyword extraction, ranking, and match explanations |

### `client/`

| File | Responsibility |
| --- | --- |
| `client/__init__.py` | Marks `client` as a Python package |
| `client/agent.py` | Interactive and one-shot Gemini MCP host, tool loop, batching, and approvals |
| `client/llm.py` | Gemini adapter, schema cleanup, history, retries, fallbacks, and tool-call parsing |
| `client/demo.py` | Offline-friendly multi-tool and failure-recovery demonstration |

### `tests/`

| File | Coverage |
| --- | --- |
| `tests/test_validation.py` | URL, date, limit, and input validation behavior |
| `tests/test_web.py` | HTML extraction, untrusted-content wrapping, and injection detection |
| `tests/test_cv_github.py` | CV selection, GitHub validation, and profile summary formatting |
| `tests/test_tracker_matching.py` | SQLite tracker behavior, statuses, keyword matching, and ranking |
| `tests/test_client.py` | Gemini fallback behavior, schema handling, approvals, tool errors, and batching |

## 13. Commands

### Start the server

```powershell
python -m server.main
```

### Start Streamable HTTP

```powershell
python -m server.main --transport streamable-http --host 127.0.0.1 --port 8000
```

### Run the AI agent

```powershell
python -m client.agent
python -m client.agent "Find machine learning internships open to African students"
```

### Run the deterministic demo

```powershell
python -m client.demo
```

### Inspect with MCP Inspector

```powershell
npx @modelcontextprotocol/inspector python -m server.main
```

### Run tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

The latest validated suite contains 53 passing tests.

## 14. Known limitations

- Gemini availability and quota depend on the configured account and model.
- Search and page fetching depend on external sites and may fail or return
  incomplete pages.
- Some websites require JavaScript and therefore do not expose readable text.
- Ranking measures textual/semantic similarity; it does not verify eligibility.
- The embedding model may download on first use. The lexical fallback is less
  semantically accurate.
- The Streamable HTTP endpoint is bound to localhost by the documented command;
  exposing it publicly would require deliberate authentication and deployment
  hardening.
- The repository intentionally ignores the local database and private CV files,
  so those are not portable through Git.

## 15. Current validation status

The project currently has:

- 11 MCP tools;
- one read-only MCP resource;
- one reusable MCP prompt;
- stdio and Streamable HTTP server transports;
- a runnable multi-tool recovery demo;
- explicit write approvals;
- validation and security boundaries around all external inputs;
- 53 passing automated tests.
