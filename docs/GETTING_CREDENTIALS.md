# Getting your DigiKey API credentials

This server needs a **Client ID** and **Client Secret** from DigiKey before any tool can make a real call. You only do this setup once; the server itself handles fetching short-lived access tokens automatically on every call (see [How the token flow works](#how-the-token-flow-works) below).

> **Use a Production app, not a Sandbox app.** DigiKey's Sandbox environment does not currently work with this server's auth flow — see [Why not Sandbox?](#why-not-sandbox) below.

## 1. Create an account

Go to [developer.digikey.com](https://developer.digikey.com) and sign in (or create a DK API Solutions account) with your regular DigiKey account.

## 2. Create a Production app

Production apps belong to an **Organization** and are shared with everyone in it (a personal Organization with just your own account is fine if you're not part of a team).

1. If you don't already have one, go to [developer.digikey.com/teams](https://developer.digikey.com/teams) and create an Organization (or join an existing one).
2. From your Organization's page, go to the **Production Apps** tab → **Create App**.
3. Give it any name (e.g. "digikey-mcp-server") and select **Product Information V4** as the API product (this is the only API this server uses — you do not need Order Support, Cart, Barcode, etc.).
4. Fill in the requested details about how you'll use the API (a short description like "personal MCP tool for checking component pricing/stock" is fine).
5. Submit. **This is not instant** — DigiKey doesn't publish a guaranteed turnaround for review, so expect to wait before the app is approved.
6. Once approved, copy the **Client ID** and **Client Secret** from the app's page.

## 3. Fill in your `.env`

In your local clone of this repo:

```bash
cp env.example .env
```

Edit `.env` and fill in:

```
DIGIKEY_CLIENT_ID=<paste your Client ID>
DIGIKEY_CLIENT_SECRET=<paste your Client Secret>
DIGIKEY_ENV=production
```

Then verify it works:

```bash
uv run mcp dev src/digikey_mcp/server.py
```

...and call the `check_auth_status` tool from the Inspector, or register the server with your MCP client (see the main [README](../README.md#register-with-an-mcp-client)) and ask it to check auth status. It should report `"token_fetch": "ok"` **and** `"product_access": "ok"`. The second one is what proves the entitlement is live; a token can be valid while every product call is rejected.

## Why not Sandbox?

Sandbox apps are instant and self-service, which makes them the obvious starting point — but they don't work with this server.

This server uses **2-legged OAuth2** (`grant_type=client_credentials`), the only flow that makes sense for an unattended MCP server: no browser, no user consent step, no refresh token to store. In DigiKey's Sandbox environment that flow is broken. `POST /v1/oauth2/token` returns a valid access token (200 OK), but every subsequent call to a product endpoint fails:

```
403 Forbidden — "The supplied client credentials are not authorized to perform this request."
```

This happens even when the app is Approved and "Product Information V4" is correctly selected and saved. DigiKey API Support confirmed on 2026-07-27 that this is a known Sandbox-side defect, not a permissions problem, and that it is on their backlog with **no expected fix date**. Their recommendation for read-only use like ours is to call Production directly.

Two notes if you hit this yourself:

- 3-legged OAuth *does* work in Sandbox — but it requires an interactive browser consent step, so it isn't a fit for this server.
- The 403 is itself off-spec: DigiKey's own [FAQ on response codes](https://developer.digikey.com/faq/api-response-unexpected-response-and-error-codes) says an app not subscribed to an API product should return 401. So a 403 here is not evidence that anything is wrong with your app.

## How the token flow works

You never need to manually generate or refresh an access token — that's what `src/digikey_mcp/auth.py` does for you:

1. On the first tool call, the server sends your `DIGIKEY_CLIENT_ID`/`DIGIKEY_CLIENT_SECRET` to DigiKey's OAuth endpoint (`POST /v1/oauth2/token`, `grant_type=client_credentials`) and gets back a short-lived `access_token`.
2. That access token is cached in memory and reused for every subsequent call.
3. Shortly before it expires (DigiKey returns the actual lifetime in `expires_in`), the server transparently fetches a new one — no restart or manual step needed.

So the Client ID/Secret in your `.env` are the only thing you ever handle by hand; the actual bearer tokens are managed automatically.

## Troubleshooting

- **`check_auth_status` reports `configured: false`** — `.env` isn't being loaded, or the variable names don't match exactly (`DIGIKEY_CLIENT_ID`, `DIGIKEY_CLIENT_SECRET`).
- **`token_fetch: failed`** — Client ID/Secret are set but wrong, or you're pointed at the wrong environment (e.g. a sandbox app's credentials with `DIGIKEY_ENV=production`, or vice versa — sandbox and production credentials are not interchangeable).
- **403 on a product call but auth succeeds** — if `DIGIKEY_ENV=sandbox`, this is the known DigiKey Sandbox defect described in [Why not Sandbox?](#why-not-sandbox); switch to a Production app. On production, it means your app was created without the "Product Information V4" API selected — edit the app in the developer portal to add it.

`check_auth_status` reports both `token_fetch` and `product_access`, because those can disagree: DigiKey will issue a valid token and then reject every product call. Only `product_access: ok` means the server actually works. The check spends one request from the daily quota to make that real call, and adds a `hint` field explaining the likely cause when product access fails.
