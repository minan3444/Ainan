"""MCP sunucusu (Streamable HTTP, JSON yanıtlı): dış yapay zekâ asistanları testleri listeler,
plan başlatır ve sonucu okur. Kimlik pipeline anahtarıdır: tek ekibi görür, süresi dolar.
Senaryo içeriği, değer veya ekran görüntüsü verilmez.
"""
import json
from collections.abc import Callable

from sqlalchemy import select

from app.adapters.persistence import planning
from app.adapters.persistence.db import Plan, Test

VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")


def _tool(name: str, description: str, **arguments: str) -> dict:
    return {"name": name, "description": description, "inputSchema": {
        "type": "object", "properties": {k: {"type": "string", "description": v} for k, v in arguments.items()},
        "required": list(arguments), "additionalProperties": False}}


TOOLS = [_tool("list_tests", "Ekibin test senaryolarının adları"),
         _tool("list_plans", "Başlatılabilecek test planları"),
         _tool("run_plan", "Bir test planını başlatır; batch_id döner", plan="Plan adı"),
         _tool("get_results", "Başlatılan koşumun durumu ve sonucu", batch_id="run_plan sonucundaki batch_id")]


def _call(session, actor: str, status: Callable, name: str, arguments: dict):
    if name == "list_tests":
        return {"tests": list(session.scalars(select(Test.name).order_by(Test.name).limit(500)))}
    if name == "list_plans":
        return {"plans": list(session.scalars(select(Plan.name).order_by(Plan.name)))}
    if name == "run_plan":
        plan = session.scalar(select(Plan).where(Plan.name == str(arguments.get("plan", ""))))
        if not plan:
            raise LookupError("plan bulunamadı")
        return {"batch_id": planning.run_plan(session, actor, plan.id).id}
    if name == "get_results":
        found = status(session, str(arguments.get("batch_id", "")))
        return {k: v for k, v in found.items() if k != "junit"}
    raise LookupError("bilinmeyen araç")


def respond(act: Callable, actor: str, status: Callable, message: dict) -> dict | None:
    """Tek JSON-RPC iletisi. Bildirimlerde (id yok) None döner."""
    if "id" not in message:
        return None
    reply = {"jsonrpc": "2.0", "id": message["id"]}
    method, params = message.get("method"), message.get("params") or {}
    if method == "initialize":
        wanted = params.get("protocolVersion")
        reply["result"] = {"protocolVersion": wanted if wanted in VERSIONS else VERSIONS[0],
                           "capabilities": {"tools": {}}, "serverInfo": {"name": "ainan", "version": "1"}}
    elif method == "ping":
        reply["result"] = {}
    elif method == "tools/list":
        reply["result"] = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            data = act(_call, actor, status, params.get("name"), params.get("arguments") or {})
            failed = False
        except Exception as exc:  # hata asistana araç sonucu olarak döner
            if not isinstance(exc, (LookupError, ValueError)) and getattr(exc, "status_code", None) != 422:
                raise
            data, failed = {"error": getattr(exc, "detail", str(exc))}, True
        reply["result"] = {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                           "isError": failed}
    else:
        reply["error"] = {"code": -32601, "message": "bilinmeyen yöntem"}
    return reply
