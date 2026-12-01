# Agent Over Protocol

Async Python A2A agent using the OpenAI-compatible API at
`https://brain.temeddix.me/v1` with the `toddler` model.

## Setup

```powershell
uv sync
```

For local test credentials, create `tests/.env` from `tests/.env.template`.
Production secrets should be supplied by Compose or Portainer environment
configuration.

## Run Locally

```powershell
$env:AGENT_BASE_URL = "http://127.0.0.1:8000"
$env:LLM_API_KEY = "your-brain-api-key"
$env:AOP_API_KEY = "your-aop-api-key"
uv run uvicorn --app-dir src agent_over_protocol.server:create_app --factory --host 0.0.0.0 --port 8000
```

`LLM_API_KEY` and `AOP_API_KEY` are required. `LLM_BASE_URL` defaults to
`https://brain.temeddix.me/v1`, and `LLM_MODEL` defaults to `toddler`.
Set those variables to use another OpenAI-compatible endpoint or model.
Existing deployments must replace `OPENROUTER_API_KEY` with `LLM_API_KEY`;
OpenRouter credentials are not reused for Brain.

Invite/discovery URLs:

- `http://127.0.0.1:8000/.well-known/agent.json`
- `http://127.0.0.1:8000/.well-known/agent-card.json`
- `http://127.0.0.1:8000/a2a`

Use `/.well-known/agent.json` as the Agent A2A URL in invite dialogs. The card
advertises `/a2a` as the JSON-RPC endpoint.

## Authentication

Every request to `/a2a` must carry `AOP_API_KEY`, either as
`Authorization: Bearer <key>` or as `X-API-Key: <key>`. Requests without it
get HTTP 401 and never reach the model. The health check (`/healthz`) and the
agent card paths stay open: the container probe sends no credentials, and A2A
clients read the card, which advertises the bearer scheme, before their first
call. The server refuses to start without `AOP_API_KEY`.

`aop.temeddix.me` also sits behind the gateway's forward-auth, so a client from
outside the gateway passes that check separately, with `Proxy-Authorization`.

## Test

```powershell
uv run ruff check .
uv run ty check .
uv run pytest
uv lock --check
```

## Podman Compose

```powershell
$env:AGENT_BASE_URL = "https://agent.example.com"
$env:LLM_API_KEY = "your-brain-api-key"
$env:AOP_API_KEY = "your-aop-api-key"
$env:AOP_HOST_PORT = "8000"
$env:FILEBROWSER_PORT = "8080"
podman compose -f compose.yaml config
podman compose -f compose.yaml build
podman compose -f compose.yaml up -d
```

For Portainer, provide the Compose environment variables explicitly in the stack
environment. Do not rely on Compose interpolation defaults.

File Browser is exposed on `${FILEBROWSER_PORT}` and serves the `agent-context`
named volume. Edit `SOUL.md` there to change the runtime context used by the
A2A agent. The agent reads `/context/SOUL.md` on each model request.

Conversation history is stored in SQLite at `/data/conversations.sqlite` on the
`agent-data` named volume. Replies retain their tool calls and results so later
turns can use the same evidence, including after a restart. Tool evidence stays
in model context; A2A responses contain only the final answer. Evidence expires
with its associated message under the conversation history limit.

The A2A agent can browse the same named volume through workspace tools. It can
list folders, read supported files, and search text under `/context`. It can
also write files there with `write_file`, which creates missing folders, appends
when asked, and rejects `.json` or `.toml` content that fails to parse. Excel
files (`.xlsx`/`.xlsm`) are read with `openpyxl` and returned
as structured sheets, rows, and cells. Other document formats are extracted
through the internal Tika sidecar and returned as JSON with text plus metadata.

## Container Build Context

Build-context ignore rules live in `.containerignore`. Portainer builds on
Podman, which reads it for the build context.
