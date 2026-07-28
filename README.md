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
| `DIGIKEY_CLIENT_ID` | — | required |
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

DigiKey's Product Information API allows **120 requests/minute** and **1,000 requests/day**. `get_bom_pricing_and_stock` defaults to the lighter pricing-only endpoint (vs. full product details) to conserve quota, and reports `requests_used` plus a warning if a run consumes a large share of the daily limit. A single large BOM (500+ lines) run more than once a day can exceed the quota — this is a DigiKey-side limit, not something the client can work around beyond backoff and caching.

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
