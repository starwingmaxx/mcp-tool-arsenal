#!/usr/bin/env python3
"""Stdio test harness: initialize -> tools/list -> exercise all 3 tools with
metering OFF (ARSENAL_FREE_CALLS=-1), then verify the paywall with metering ON.
"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def run(env_extra, calls):
    store = os.path.join(tempfile.mkdtemp(), "usage.json")
    env = dict(os.environ, ARSENAL_STORE=store, ARSENAL_USER="test-user", **env_extra)
    proc = subprocess.Popen(
        [sys.executable, os.path.join(HERE, "server.py")],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env,
    )

    def rpc(obj):
        proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
        proc.stdin.flush()
        if obj.get("id") is None:
            return None
        return json.loads(proc.stdout.readline())

    init = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "tool-arsenal-mcp", init
    rpc({"jsonrpc": "2.0", "method": "notifications/initialized"})
    tools = rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    names = [t["name"] for t in tools["result"]["tools"]]
    assert names == ["search_tools", "get_tool", "list_categories"], names
    out = []
    for i, (name, args) in enumerate(calls):
        r = rpc({"jsonrpc": "2.0", "id": 10 + i, "method": "tools/call",
                 "params": {"name": name, "arguments": args}})
        out.append(r["result"]["content"][0]["text"])
    proc.terminate()
    return out


def main():
    res = run({"ARSENAL_FREE_CALLS": "-1"}, [
        ("list_categories", {}),
        ("search_tools", {"query": "codex", "limit": 5}),
        ("search_tools", {"status": "verified", "category": "開発・実装", "limit": 3}),
        ("get_tool", {"id": "LLM-01"}),
        ("get_tool", {"name": "Codex"}),
    ])
    cats = json.loads(res[0])
    assert cats["total_tools"] == 129, cats["total_tools"]
    s1 = json.loads(res[1])
    assert s1["count"] >= 1 and any("Codex" in t["name"] for t in s1["tools"]), s1
    s2 = json.loads(res[2])
    assert s2["count"] >= 1 and all(t["status"] == "verified" for t in s2["tools"]), s2
    g1 = json.loads(res[3])
    assert g1["id"] == "LLM-01" and g1["measured_notes"], g1
    g2 = json.loads(res[4])
    assert g2["id"] == "LLM-01", g2
    print("PASS metering-off: categories/search/filter/get_tool(id+name)")

    res2 = run({}, [("list_categories", {})] * 7)
    kinds = ["paywall" if "Usage Limit Reached" in t else "ok" for t in res2]
    assert kinds == ["ok"] * 5 + ["paywall"] * 2, kinds
    print("PASS metering-on: 5 free calls then paywall:", kinds)


if __name__ == "__main__":
    main()
