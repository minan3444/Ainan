"""Kalan koşum için Jira kaydı. Aynı senaryonun açık kaydı varsa yenisi açılmaz.

Ortam değişkenleri (.env): TAP_JIRA_URL (https://jira.kurum.local), TAP_JIRA_TOKEN,
TAP_JIRA_PROJECT (ör. QA). Kayda yalnız senaryo adı ve koşum numarası yazılır.
"""
import hashlib
import os

import httpx


def report(event, http: httpx.Client, project: str) -> str | None:
    """Açılan kaydın anahtarı; kayıt gerekmiyorsa None. 'error' (ortam sorunu) kayıt açmaz."""
    if event.status != "failed":
        return None
    label = "ainan-" + hashlib.sha256(event.test.encode()).hexdigest()[:16]
    jql = f'project = "{project}" AND labels = "{label}" AND statusCategory != Done'
    found = http.get("/rest/api/2/search", params={"jql": jql, "maxResults": 1, "fields": "key"})
    if found.raise_for_status().json()["issues"]:
        return None
    reply = http.post("/rest/api/2/issue", json={"fields": {
        "project": {"key": project}, "issuetype": {"name": "Bug"}, "labels": [label],
        "summary": f"Otomasyon testi kaldı: {event.test}"[:250],
        "description": f"Ainan koşum numarası: {event.run_id}"}})
    return reply.raise_for_status().json()["key"]


def register(registry):
    url, token, project = (os.environ.get(f"TAP_JIRA_{name}", "") for name in ("URL", "TOKEN", "PROJECT"))
    if not (url.startswith("https://") and token and project.isalnum()):
        raise ValueError("TAP_JIRA_URL (https), TAP_JIRA_TOKEN ve TAP_JIRA_PROJECT gerekli")

    def note(event):
        with httpx.Client(base_url=url, headers={"Authorization": f"Bearer {token}"}, timeout=10) as http:
            report(event, http, project)

    registry.on_run_finished(note)
