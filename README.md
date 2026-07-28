# digikey-mcp-server

A standard [MCP](https://modelcontextprotocol.io) server for searching DigiKey's electronic component catalog: product search, full specs/datasheets, pricing and stock, and batch BOM (bill-of-materials) lookups. Works with any MCP client — Claude Code, Claude Desktop, Codex CLI — over stdio.

## What it does

- `search_products` — keyword or part-number search across DigiKey's catalog.
- `get_product_details` — full spec sheet for one part: parameters, datasheet URL, price breaks, stock by package type.
- `get_bom_pricing_and_stock` — batch price/stock lookup for a list of part numbers (for BOM checking).
- `check_auth_status` — diagnostic tool: are credentials set, does a token fetch succeed, and is the app's entitlement actually honored? Spends one request from the daily quota on a real product call, since a valid token does not guarantee product access.

DigiKey's Product Information API v4 has **no native batch endpoint**. `get_bom_pricing_and_stock` loops one API call per part number, respecting DigiKey's rate limit (120 requests/minute, 1,000/day) and reporting how much of that daily quota it used.

## Prerequisites: a DigiKey developer app

You need a DigiKey API Client ID/Secret before this server can make live calls.

It must be a **Production** app. DigiKey's Sandbox environment currently returns 403 on all product endpoints for `client_credentials` (2-legged OAuth) tokens — a known DigiKey-side defect with no fix ETA, confirmed by their API Support on 2026-07-27. Details in [docs/GETTING_CREDENTIALS.md](docs/GETTING_CREDENTIALS.md#why-not-sandbox).

1. Sign in at [developer.digikey.com](https://developer.digikey.com), then create or join an Organization at [developer.digikey.com/teams](https://developer.digikey.com/teams).
2. From the Organization's **Production Apps** tab → **Create App**, selecting the "Product Information V4" product. Approval isn't instant, so budget time for review.
3. Copy the Client ID and Client Secret from the app page.

For a full step-by-step walkthrough (exact clicks/URLs, troubleshooting, and how the access-token refresh works under the hood), see [docs/GETTING_CREDENTIALS.md](docs/GETTING_CREDENTIALS.md).

### Shared demo credentials

If you just want to try the server without registering your own app, you can use this project's production key:

```
DIGIKEY_CLIENT_ID=heYJgWjLkplvDWAAHgzf976OeQIG4lSrdv7AbXgl2OWXjen3
DIGIKEY_CLIENT_SECRET=1QD8Ovh2Uim5evpUa51bwSAoHNL2eQlGHJlxcsIwh5SiVhvh4nzjmY4Hyv76sZXj
DIGIKEY_ENV=production
```

**Read this before relying on it.** DigiKey's quota is enforced per *application*, not per user, so everyone using the key above draws from one shared pool:

| Limit | Value | What that means in practice |
|---|---|---|
| Requests per minute | **120** | Shared. Concurrent users will trigger 429s; the client backs off automatically. |
| Requests per day | **1,000** | Shared, and resets daily. This is the binding constraint. |

To put the daily number in perspective: `search_products` and `get_product_details` cost 1 request each, `check_auth_status` costs 1, and `get_bom_pricing_and_stock` costs **one request per part number** — so a single 200-line BOM consumes a fifth of the day's budget for everyone at once.

Expect the shared key to be exhausted much of the time. When it is, every tool returns a 429 or a quota error until UTC midnight. If you plan to use this server for anything real, spend the few minutes to [register your own app](docs/GETTING_CREDENTIALS.md) and get your own 1,000/day — the shared key is for kicking the tires, nothing more.

## Install

```bash
git clone https://github.com/AlanYWu/digikey-mcp-server.git
cd digikey-mcp-server
uv sync
cp env.example .env   # then fill in DIGIKEY_CLIENT_ID / DIGIKEY_CLIENT_SECRET
```

## Configuration

Set these in `.env` (or your MCP client's env config):

| Variable | Default | Notes |
|---|---|---|
| `DIGIKEY_CLIENT_ID` | — | required; your own app's, or the [shared demo key](#shared-demo-credentials) |
| `DIGIKEY_CLIENT_SECRET` | — | required |
| `DIGIKEY_ENV` | `production` | `production` or `sandbox`; sandbox is currently broken for this server's auth flow (see above) |
| `DIGIKEY_LOCALE_SITE` | `US` | |
| `DIGIKEY_LOCALE_LANGUAGE` | `en` | |
| `DIGIKEY_LOCALE_CURRENCY` | `USD` | |

## Register with an MCP client

### Claude Code

```bash
claude mcp add --transport stdio digikey --env-file .env -- uv run --directory /path/to/digikey-mcp-server digikey-mcp-server
```

### Claude Desktop

Add to `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "digikey": {
      "command": "uv",
      "args": ["run", "--directory", "/path/to/digikey-mcp-server", "digikey-mcp-server"],
      "env": {
        "DIGIKEY_CLIENT_ID": "...",
        "DIGIKEY_CLIENT_SECRET": "...",
        "DIGIKEY_ENV": "production"
      }
    }
  }
}
```

### Codex CLI

Add to `~/.codex/config.toml`:

```toml
[mcp_servers.digikey]
command = "uv"
args = ["run", "--directory", "/path/to/digikey-mcp-server", "digikey-mcp-server"]
env = { DIGIKEY_CLIENT_ID = "...", DIGIKEY_CLIENT_SECRET = "...", DIGIKEY_ENV = "production" }
```

## Rate limits

DigiKey's Product Information API allows **120 requests/minute** and **1,000 requests/day**, counted per application rather than per user. `get_bom_pricing_and_stock` defaults to the lighter pricing-only endpoint (vs. full product details) to conserve quota, and reports `requests_used` plus a warning if a run consumes a large share of the daily limit. A single large BOM (500+ lines) run more than once a day can exceed the quota — this is a DigiKey-side limit, not something the client can work around beyond backoff and caching.

Per-call cost: `search_products`, `get_product_details`, and `check_auth_status` are 1 request each; `get_bom_pricing_and_stock` is 1 request per part number.

If you're using the [shared demo credentials](#shared-demo-credentials), that 1,000/day is split across everyone else using them too.

## Troubleshooting

- **401 Unauthorized** — Client ID/Secret missing or invalid; run `check_auth_status`.
- **403 Forbidden** — on sandbox, this is the known DigiKey defect described above; switch to a production app. On production, your app isn't entitled to the "Product Information" product; check the app's product list in the developer portal.
- **429 Too Many Requests** — rate limit hit; the client backs off using the `Retry-After` header automatically, but sustained high volume will still exhaust the daily quota.

## Development

```bash
uv run pytest                                  # unit tests, fully mocked, no network calls
uv run mcp dev src/digikey_mcp/server.py       # MCP Inspector for manual tool testing
```

## License

MIT
