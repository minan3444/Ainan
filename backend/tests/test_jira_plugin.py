"""Jira kaydı: taklit sunucuyla; tekrar eden kayıt açılmaz."""
import json

import httpx

from app.adapters.connectors.integrations import jira_report
from tap_sdk import RunFinished


def test_one_open_issue_per_scenario():
    created = []

    def server(request):
        if request.method == "GET":
            return httpx.Response(200, json={"issues": [{"key": "QA-1"}] if created else []})
        created.append(json.loads(request.content)["fields"])
        return httpx.Response(201, json={"key": "QA-1"})

    http = httpx.Client(base_url="https://jira.test", transport=httpx.MockTransport(server))
    failed = RunFinished("r1", "Giriş", "failed", None)
    assert jira_report(RunFinished("r0", "Giriş", "error", None), http, "QA") is None
    assert jira_report(failed, http, "QA") == "QA-1"
    assert jira_report(failed, http, "QA") is None
    assert len(created) == 1 and "r1" in created[0]["description"]
