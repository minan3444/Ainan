"""MCP: anahtarsız erişim yok; asistan listeler, plan başlatır, sonucu okur."""
import json

from test_platform import SOURCE, app, client, db  # noqa: F401  (fixtures)


def test_assistant_lists_runs_and_reads_results(app, db):  # noqa: F811
    admin = client(app, "admin")
    test = admin.post("/api/tests", json={"source": SOURCE}).json()["id"]
    suite = admin.post("/api/suites", json={"name": "Duman", "test_ids": [test]}).json()["id"]
    admin.post("/api/plans", json={"name": "Gece", "environment_id": 1, "suite_ids": [suite]})
    team = admin.get("/api/me").json()["teams"][0]["id"]
    token = admin.post("/api/agents", json={"name": "asistan", "kind": "pipeline", "team_id": team}).json()["token"]
    outside = client(app)
    outside.headers.pop("x-requested-with", None)

    def call(method, params=None, key=token, **extra):
        return outside.post("/api/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
                            headers={"Authorization": f"Bearer {key}", **extra})

    def tool(name, **arguments):
        result = call("tools/call", {"name": name, "arguments": arguments}).json()["result"]
        return result["isError"], json.loads(result["content"][0]["text"])

    assert call("tools/list", key="yanlis").status_code == 401
    assert call("tools/list", Origin="https://kotu.ornek").status_code == 403
    assert call("initialize", {"protocolVersion": "2025-03-26"}).json()["result"]["protocolVersion"] == "2025-03-26"
    assert outside.post("/api/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized"},
                        headers={"Authorization": f"Bearer {token}"}).status_code == 202
    assert {t["name"] for t in call("tools/list").json()["result"]["tools"]} == {
        "list_tests", "list_plans", "run_plan", "get_results"}
    assert tool("list_plans") == (False, {"plans": ["Gece"]})
    assert tool("run_plan", plan="yok")[0]
    failed, started = tool("run_plan", plan="Gece")
    assert not failed
    failed, status = tool("get_results", batch_id=started["batch_id"])
    assert not failed and status["total"] == 1 and status["done"] is False and "junit" not in status
    assert outside.get("/api/mcp").status_code == 405  # akış yok: MCP standardının istediği yanıt
