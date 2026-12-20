# Tool Arsenal MCP — Measured AI-Tool Catalog

An MCP server that serves a catalog of **129 AI tools actually used and
measured** by one operator (the public site https://tool-arsenal.pages.dev/
is the human-readable edition). Every entry carries a verification status
and real measured notes — results, caveats, timings — from hands-on use,
not marketing copy.

## Tools

- `search_tools` — keyword (AND), category and verification-status
  (`verified` / `connected` / `partial` / `candidate`) search over the catalog
- `get_tool` — full record for one tool by id (e.g. `LLM-01`) or name,
  including the measured notes
- `list_categories` — categories with counts and status breakdown

Data snapshot: 129 tools (verified 47 / connected 37 / partial 20 /
candidate 25) across 9 categories. Source data lives in `tools.json`,
extracted from the public site; no credentials, local paths or secrets
are included (scanned and eyeball-checked before publishing).

## Run

```bash
python3 server.py            # stdio
python3 server.py --http 8080  # Streamable HTTP, POST /mcp, GET / health
python3 test_client.py       # local verification
```

Metering: first 5 calls per user are free, then a paywall message is
returned (`ARSENAL_FREE_CALLS`, `ARSENAL_CHECKOUT_URL`, …). On MCPize the
local metering is disabled (`ARSENAL_FREE_CALLS=-1`) because the platform
handles subscription billing at the gateway.

Stdlib only. No dependencies.
