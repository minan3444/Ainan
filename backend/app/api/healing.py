"""Kalan koşum için yapay zekâ yardımı (açıklama, yeni hedef önerisi). Yalnız kullanıcı isteyince."""
from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app.adapters.persistence import proposals
from app.adapters.persistence.db import HealingProposal, Run, Test, User
from app.application import explain
from app.application.heal import ATTEMPTS, PROMPT_VERSION, propose
from app.domain.failure import likely_cause
from app.domain.model import Target


def view(p: HealingProposal, name: str = "") -> dict:
    return {"id": p.id, "run_id": p.run_id, "step": p.step_number, "test_id": p.test_id, "test": name,
            "old": Target.model_validate(p.old_target).describe(),
            "new": Target.model_validate(p.new_target).describe(),
            "confidence": p.confidence, "reason": p.reason, "status": p.status, "decided_by": p.decided_by}


def router(db, require, provider) -> APIRouter:
    routes = APIRouter(prefix="/api")

    @routes.post("/runs/{job}/steps/{number}/proposal")
    def suggest(job: str, number: int, user: User = require("designer")):
        with db.begin() as session:
            _, step = proposals.failed_step(session, job, number)
            if waiting := proposals.pending(session, job, number):
                return {"proposal": view(waiting)}
            action, old, page = step.description.split(" ", 1)[0], Target.model_validate(step.target), step.page
        model = provider()
        found, outcome, attempts = None, "invalid", ATTEMPTS
        try:
            found, attempts = propose(model.complete, action, old, page)
            outcome = "proposed" if found else "none"
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        finally:
            with db.begin() as session:
                proposals.decision(session, user.username, "healing", model.model, PROMPT_VERSION, outcome, attempts)
        if not found:
            return {"proposal": None}
        with db.begin() as session:
            saved = proposals.add(session, job, number, found.target.model_dump(exclude_none=True),
                                  found.confidence, found.reason)
            return {"proposal": view(saved)}

    @routes.post("/runs/{job}/explanation")
    def explanation(job: str, user: User = require("designer")):
        with db.begin() as session:
            run = session.scalar(select(Run).where(Run.id == job))  # ekip süzgeci sorguda uygulanır
            if not run:
                raise LookupError("koşum bulunamadı")
            if run.status not in ("failed", "error"):
                raise HTTPException(422, "yalnız kalan koşum açıklanır")
            steps = [(s.passed, s.description, s.error, s.evidence) for s in sorted(run.steps, key=lambda s: s.number)]
            cause = run.cause or likely_cause(run.status, [s[2] for s in steps] + [run.error], run.tries)
            request = explain.facts(cause, steps, run.error)
        model = provider()
        outcome, attempts = "invalid", explain.ATTEMPTS
        try:
            found, attempts = explain.explain(model.complete, request)
            outcome = "explained"
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        finally:
            with db.begin() as session:
                proposals.decision(session, user.username, "explain", model.model, explain.PROMPT_VERSION,
                                   outcome, attempts)
        return found.model_dump()

    @routes.get("/proposals")
    def listing(user: User = require("viewer")):
        with db.begin() as session:
            rows = session.execute(select(HealingProposal, Test.name).join(Test, HealingProposal.test_id == Test.id)
                                   .order_by(HealingProposal.id.desc()).limit(100)).all()
            return [view(p, name) for p, name in rows]

    def settle(proposal_id: int, user: User, approve: bool):
        try:
            with db.begin() as session:
                return view(proposals.decide(session, user.username, proposal_id, approve))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @routes.post("/proposals/{proposal_id}/approve")
    def approve(proposal_id: int, user: User = require("designer")):
        return settle(proposal_id, user, True)

    @routes.post("/proposals/{proposal_id}/reject")
    def reject(proposal_id: int, user: User = require("designer")):
        return settle(proposal_id, user, False)

    return routes
