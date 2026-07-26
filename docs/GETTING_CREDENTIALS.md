# Getting your DigiKey API credentials

This server needs a **Client ID** and **Client Secret** from DigiKey before any tool can make a real call. You only do this setup once; the server itself handles fetching short-lived access tokens automatically on every call (see [How the token flow works](#how-the-token-flow-works) below).

## 1. Create an account

Go to [developer.digikey.com](https://developer.digikey.com) and sign in (or create a DK API Solutions account) with your regular DigiKey account. **You do not need an Organization for this step** — Sandbox apps are personal, tied to your individual developer account, not to an Organization. (Organizations are only relevant later, for Production apps — see step 4.)

## 2. Create a Sandbox app (start here)

Sandbox apps are instant and self-service — no approval wait, and no Organization required — so this is the right place to start, even if you eventually want production data.

1. Click the dropdown under your name in the top-right corner of the portal.
2. Select **Apps**.
3. Click **Create Sandbox App**.
4. Give it any name (e.g. "digikey-mcp-server") and select **Product Information V4** as the API product (this is the only API this server uses — you do not need Order Support, Cart, Barcode, etc.).
5. Click **Add sandbox app**.
6. Copy the **Client ID** and **Client Secret** shown on the app's page.

Note: sandbox responses are structurally correct (same JSON shape as production) but the actual prices/stock numbers are not real — it's for verifying the plumbing works, not for real BOM pricing. Sandbox apps are visible only to you, not shared with your Organization.

## 3. Fill in your `.env`

In your local clone of this repo:

```bash
cp env.example .env
```

Edit `.env` and fill in:

```
DIGIKEY_CLIENT_ID=<paste your Client ID>
DIGIKEY_CLIENT_SECRET=<paste your Client Secret>
DIGIKEY_ENV=sandbox
```

Then verify it works:

```bash
uv run mcp dev src/digikey_mcp/server.py
```

...and call the `check_auth_status` tool from the Inspector, or register the server with your MCP client (see the main [README](../README.md#register-with-an-mcp-client)) and ask it to check auth status. It should report `"configured": true, "token_fetch": "ok"`.

## 4. When you're ready for real data: create a Production app

Unlike Sandbox apps, Production apps belong to an **Organization** and are shared with everyone in it (a personal Organization with just your own account is fine if you're not part of a team).

1. If you don't already have one, go to [developer.digikey.com/teams](https://developer.digikey.com/teams) and create an Organization (or join an existing one).
2. From your Organization's page, go to the **Production Apps** tab → **Create App**.
3. Select **Product Information V4** again.
4. Fill in the requested details about how you'll use the API (a short description like "personal MCP tool for checking component pricing/stock" is fine).
5. Submit. **This is not instant** — DigiKey doesn't publish a guaranteed turnaround for review, so expect to wait before the app is approved.
6. Once approved, copy that app's Client ID/Secret into `.env` and set `DIGIKEY_ENV=production`.

## How the token flow works

You never need to manually generate or refresh an access token — that's what `src/digikey_mcp/auth.py` does for you:

1. On the first tool call, the server sends your `DIGIKEY_CLIENT_ID`/`DIGIKEY_CLIENT_SECRET` to DigiKey's OAuth endpoint (`POST /v1/oauth2/token`, `grant_type=client_credentials`) and gets back a short-lived `access_token`.
2. That access token is cached in memory and reused for every subsequent call.
3. Shortly before it expires (DigiKey returns the actual lifetime in `expires_in`), the server transparently fetches a new one — no restart or manual step needed.

So the Client ID/Secret in your `.env` are the only thing you ever handle by hand; the actual bearer tokens are managed automatically.

## Troubleshooting

- **`check_auth_status` reports `configured: false`** — `.env` isn't being loaded, or the variable names don't match exactly (`DIGIKEY_CLIENT_ID`, `DIGIKEY_CLIENT_SECRET`).
- **`token_fetch: failed`** — Client ID/Secret are set but wrong, or you're pointed at the wrong environment (e.g. a sandbox app's credentials with `DIGIKEY_ENV=production`, or vice versa — sandbox and production credentials are not interchangeable).
- **403 on a product call but auth succeeds** — your app was created without the "Product Information V4" API selected; edit the app in the developer portal to add it.
