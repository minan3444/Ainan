"""İyileştirme önerisi kuyruğu. Onay, senaryoya yeni bir sürüm ekler; koşum sonucu değişmez."""
import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.access import audit
from app.adapters.persistence import repository
from app.adapters.persistence.db import AiDecision, HealingProposal, Run, RunStep, Test, now
from app.adapters.ops.files import load_yaml
from app.domain.model import Target


def failed_step(db: Session, run_id: str, number: int) -> tuple[Run, RunStep]:
    run = db.get(Run, run_id)
    step = next((s for s in run.steps if s.number == number), None) if run else None
    if not step or step.passed or not step.page or not step.target:
        raise LookupError("öneri istenebilecek bir adım bulunamadı")
    return run, step


def pending(db: Session, run_id: str, number: int) -> HealingProposal | None:
    return db.scalar(select(HealingProposal).where(
        HealingProposal.run_id == run_id, HealingProposal.step_number == number,
        HealingProposal.status == "pending"))


def decision(db: Session, actor: str, kind: str, model: str, prompt: str, outcome: str, attempts: int = 0):
    db.add(AiDecision(actor=actor, kind=kind, model=model[:100], prompt_version=prompt,
                      outcome=outcome, attempts=attempts))
    audit.record(db, actor, f"ai.{kind}_requested", model=model, outcome=outcome)


def add(db: Session, run_id: str, number: int, new: dict, confidence: int, reason: str) -> HealingProposal:
    run, step = failed_step(db, run_id, number)
    found = HealingProposal(
        project_id=run.project_id, run_id=run_id, step_number=number, test_id=run.version.test_id,
        action=step.description.split(" ", 1)[0], old_target=step.target, new_target=new,
        confidence=confidence, reason=reason[:500])
    db.add(found)
    db.flush()
    return found


def _replace(source: str, action: str, old: dict, new: dict) -> str:
    data = load_yaml(source)
    changed = 0
    for step in [*(data.get("setup") or []), *(data.get("steps") or []), *(data.get("teardown") or [])]:
        if step.get("action") == action and step.get("target") \
                and Target.model_validate(step["target"]) == Target.model_validate(old):
            step["target"] = new
            changed += 1
    if not changed:
        raise ValueError("hedef senaryoda bulunamadı (adım bloğunda veya değişkenli olabilir); elle düzeltin")
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def decide(db: Session, actor: str, proposal_id: int, approve: bool) -> HealingProposal:
    found = db.get(HealingProposal, proposal_id)
    if not found:
        raise LookupError("öneri bulunamadı")
    if found.status != "pending":
        raise ValueError("bu öneri zaten sonuçlandırılmış")
    if approve:
        test = db.get(Test, found.test_id)
        source = _replace(test.versions[-1].source, found.action, found.old_target, found.new_target)
        screen = test.screen  # ekran adı sonradan değişmiş olabilir; eski metin geri getirmesin
        repository.save_test(db, source, actor, test.id).screen = screen
    found.status, found.decided_by, found.decided_at = "approved" if approve else "rejected", actor, now()
    audit.record(db, actor, f"healing.{found.status}", proposal_id=found.id, test_id=found.test_id)
    return found
