#!/usr/bin/env python3
"""Tool Arsenal MCP Server - measured AI-tool catalog (129 entries) as MCP tools.
Data: tools.json, extracted from the public "Measured Tool Arsenal" site
(https://tool-arsenal.pages.dev/), itself built from a hands-on weapons ledger.
Every entry carries a verification status and real measured notes - no hearsay.
Stdlib only. Transports: stdio (default) and Streamable HTTP (--http PORT, POST /mcp).
Metering: first FREE_CALLS calls per user id are free; beyond that tools return a
paywall message (same pattern as the ThumbTitle MCP server).
Env: ARSENAL_FREE_CALLS, ARSENAL_CHECKOUT_URL, ARSENAL_PRICE_LABEL,
     ARSENAL_STORE, ARSENAL_USER
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

FREE_CALLS = int(os.environ.get("ARSENAL_FREE_CALLS", "5"))
CHECKOUT_URL = os.environ.get("ARSENAL_CHECKOUT_URL", "https://mcpize.com/mcp/mcp-tool-arsenal")
PRICE_LABEL = os.environ.get("ARSENAL_PRICE_LABEL", "USD 5/month on MCPize (publisher keeps 80%)")
STORE_PATH = os.environ.get("ARSENAL_STORE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "usage.json"))
PROTOCOL_VERSION = "2024-11-05"
DATA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools.json")

with open(DATA_PATH, "r", encoding="utf-8") as f:
    TOOLS_DATA = json.load(f)
BY_ID = {t["id"].upper(): t for t in TOOLS_DATA}


def _load_store():
    try:
        with open(STORE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_store(store):
    try:
        tmp = STORE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(store, f, ensure_ascii=False)
        os.replace(tmp, STORE_PATH)
    except Exception:
        pass  # read-only container FS must not break tool calls


def charge(user_id):
    if FREE_CALLS < 0:
        return True, 0  # metering off: platform (e.g. MCPize) handles billing
    store = _load_store()
    used = int(store.get(user_id, 0)) + 1
    store[user_id] = used
    _save_store(store)
    return used <= FREE_CALLS, used


def paywall_text(tool_name, user_id, used):
    return (
        "Usage Limit Reached for `" + tool_name + "`\n\n"
        "Your " + str(FREE_CALLS) + " free calls are used up (" + str(used) + " calls).\n\n"
        "### Unlock: " + PRICE_LABEL + "\n"
        "Checkout: " + CHECKOUT_URL + "\n\n"
        "*User Ref: `" + user_id + "`*"
    )


STATUS_MAP = {
    "verified": "verified", "connected": "connected",
    "partial": "partial", "candidate": "candidate",
}


def _brief(t):
    return {"id": t["id"], "name": t["name"], "category": t["category"],
            "status": t["status"], "status_label": t["status_label"],
            "summary": t["summary"]}


def tool_search_tools(args):
    q = str(args.get("query", "")).strip().lower()
    cat = str(args.get("category", "")).strip()
    status = str(args.get("status", "")).strip().lower()
    try:
        limit = int(args.get("limit", 10))
    except Exception:
        limit = 10
    limit = max(1, min(50, limit))
    out = []
    for t in TOOLS_DATA:
        if cat and t["category"] != cat:
            continue
        if status and t["status"] != status:
            continue
        if q:
            hay = (t["name"] + " " + t["summary"] + " " + t["measured"] + " " + t["category"]).lower()
            if not all(w in hay for w in q.split()):
                continue
        out.append(_brief(t))
    return {"count": len(out), "returned": min(len(out), limit), "tools": out[:limit]}


def tool_get_tool(args):
    key = str(args.get("id", "") or args.get("name", "")).strip()
    if not key:
        raise ValueError("id (e.g. LLM-01) or name is required")
    t = BY_ID.get(key.upper())
    if t is None:
        for cand in TOOLS_DATA:
            if key.lower() in cand["name"].lower():
                t = cand
                break
    if t is None:
        raise ValueError("tool not found: " + key)
    return {"id": t["id"], "name": t["name"], "category": t["category"],
            "status": t["status"], "status_label": t["status_label"],
            "summary": t["summary"], "measured_notes": t["measured"],
            "source": "https://tool-arsenal.pages.dev/tools/" + t["id"]}


def tool_list_categories(args):
    cats = {}
    for t in TOOLS_DATA:
        c = cats.setdefault(t["category"], {"category": t["category"], "count": 0, "statuses": {}})
        c["count"] += 1
        c["statuses"][t["status"]] = c["statuses"].get(t["status"], 0) + 1
    statuses = {}
    for t in TOOLS_DATA:
        statuses[t["status"]] = statuses.get(t["status"], 0) + 1
    return {"total_tools": len(TOOLS_DATA), "status_totals": statuses,
            "categories": sorted(cats.values(), key=lambda c: -c["count"])}


TOOLS = {
    "search_tools": {
        "description": "Search a catalog of 129 AI tools that were actually used and measured by one operator. Filter by keyword, category, and verification status (verified/connected/partial/candidate). Returns id, name, category, status and summary per tool.",
        "inputSchema": {"type": "object", "properties": {
            "query": {"type": "string", "description": "Keywords (space-separated, AND match) searched in names, summaries and measured notes"},
            "category": {"type": "string", "description": "Exact category name (see list_categories)"},
            "status": {"type": "string", "description": "verified | connected | partial | candidate"},
            "limit": {"type": "integer", "description": "Max results (default 10, max 50)"}}},
        "handler": tool_search_tools,
    },
    "get_tool": {
        "description": "Get the full record of one catalog tool: verification status, what it is for, and the hands-on measured notes (results, caveats, measured numbers) from real use.",
        "inputSchema": {"type": "object", "properties": {
            "id": {"type": "string", "description": "Catalog id such as LLM-01 (or use name)"},
            "name": {"type": "string", "description": "Tool name or part of it (used when id is omitted)"}},
            "required": []},
        "handler": tool_get_tool,
    },
    "list_categories": {
        "description": "List all categories in the measured tool catalog with per-category counts and verification-status breakdown, plus overall totals.",
        "inputSchema": {"type": "object", "properties": {}},
        "handler": tool_list_categories,
    },
}


def handle_rpc(req, user_id):
    method = req.get("method", "")
    rid = req.get("id")
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "tool-arsenal-mcp", "version": "0.1.0"}}}
    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": [
            {"name": n, "description": t["description"], "inputSchema": t["inputSchema"]}
            for n, t in TOOLS.items()]}}
    if method == "tools/call":
        params = req.get("params", {})
        name = params.get("name", "")
        args = params.get("arguments", {}) or {}
        tool = TOOLS.get(name)
        if not tool:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": "unknown tool: " + name}}
        allowed, used = charge(user_id)
        if not allowed:
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": paywall_text(name, user_id, used)}], "isError": True}}
        try:
            data = tool["handler"](args)
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}]}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": "Error: " + str(e)}], "isError": True}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method not found: " + method}}


def serve_stdio():
    user_id = os.environ.get("ARSENAL_USER", "local-user")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue
        resp = handle_rpc(req, user_id)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def serve_http(port):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            payload = b'{"status":"ok","server":"tool-arsenal-mcp"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_POST(self):
            if self.path.rstrip("/") not in ("/mcp", ""):
                self.send_response(404)
                self.end_headers()
                return
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if length else b"{}"
            user_id = self.headers.get("X-User-Id", "http-user")
            try:
                req = json.loads(body.decode("utf-8"))
            except Exception:
                self.send_response(400)
                self.end_headers()
                return
            resp = handle_rpc(req, user_id)
            payload = json.dumps(resp, ensure_ascii=False).encode("utf-8") if resp else b""
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            if payload:
                self.wfile.write(payload)

        def log_message(self, *a):
            pass

    HTTPServer(("0.0.0.0", port), H).serve_forever()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--http":
        port = int(sys.argv[2]) if len(sys.argv) > 2 else int(os.environ.get("PORT", "8080"))
        serve_http(port)
    else:
        serve_stdio()
