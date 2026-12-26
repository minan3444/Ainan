"""Yapay zekâ kalite ölçümü komutu."""
import json
import sys
from datetime import datetime

from app.adapters.access.vault import Vault
from app.adapters.assistant import ai
from app.adapters.assistant.llm import LLMError
from app.adapters.ops.logs import redact
from app.adapters.persistence.db import connect
from app.application import evaluate
from app.cli import common


def evaluate_ai() -> int:
    """Kayıtlı sağlayıcıyla altın veri setini koşar (model başına 20 istek; ücretli olabilir)."""
    db, config = connect(common.database_url()), common.load_config()
    try:
        with db.begin() as session:
            model = ai.load_provider(session, Vault(common.ROOT / "data" / "master.key"),
                                     config.llm_allowed_urls, config.llm_ca_file)
        complete = evaluate.patient(model.complete, LLMError)
        report = evaluate.evaluate(complete, progress=print)
        healing = evaluate.evaluate_healing(complete)
        print(f"Öneri doğruluğu · {healing['prompt']}: {healing['passed']}/{healing['total']}")
        report["healing"] = healing
    except LLMError as exc:
        print(f"HATA: {redact(str(exc))}", file=sys.stderr)
        return 2
    print(f"{model.model} · {report['prompt']}: {report['passed']}/{report['total']} "
          f"(%{100 * report['passed'] // report['total']})")
    (common.ROOT / "logs" / "eval.jsonl").parent.mkdir(exist_ok=True)
    with (common.ROOT / "logs" / "eval.jsonl").open("a", encoding="utf-8") as out:
        out.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"),
                              "model": model.model, **report}, ensure_ascii=False) + "\n")
    return 0
