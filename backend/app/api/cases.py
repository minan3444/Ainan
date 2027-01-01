"""Test senaryoları: liste, ayrıntı, kayıt, onay, karantina, YAML dönüşümü."""
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import selectinload, sessionmaker
from yaml import YAMLError

from app.adapters.ops.config import Config
from app.adapters.ops.files import load_yaml, to_yaml
from app.adapters.persistence import repository, retention
from app.adapters.persistence.db import Test, User, among
from app.api.views import approval
from app.domain.model import test_code
from app.domain.values import MAX_TESTS


class TestSource(BaseModel):
    source: str = Field(max_length=50_000)
    project: str | None = Field(default=None, max_length=100)  # None: değiştirme, "": kaldır


class Selection(BaseModel):
    test_ids: list[int] = Field(min_length=1, max_length=MAX_TESTS)


class Approval(BaseModel):
    version: int
    content: str = Field(max_length=64)  # inceleme sırasında alınan parmak izi


class Quarantine(BaseModel):
    days: int = Field(ge=0, le=90)
    reason: str = Field(default="", max_length=200)


class Conversion(BaseModel):
    source: str | None = Field(default=None, max_length=50_000)
    case: dict | None = None


def router(db: sessionmaker, require, config: Config, artifacts: Path) -> APIRouter:
    api = APIRouter()

    @api.get("/api/tests")
    def tests(user: User = require("viewer")):
        with db.begin() as session:
            return [{"id": t.id, "code": test_code(t.id), "name": t.name, "screen": t.screen, "tags": t.tags,
                     "priority": t.priority or "P2", "platform": t.platform or "web",
                     "team_id": t.project_id, "quarantined": repository.quarantined(t),
                     "project_id": t.product_id, "project": t.product.name if t.product else "",
                     "version": t.versions[-1].number, "approval": approval(session, t),
                     "updated_by": t.versions[-1].created_by,
                     "updated_at": t.versions[-1].created_at.isoformat() + "Z"}
                    for t in session.scalars(select(Test).options(selectinload(Test.versions))
                                             .order_by(Test.screen, Test.name))]

    @api.post("/api/tests/delete")
    def delete(body: Selection, user: User = require("runner")):
        with db.begin() as session:  # sorgu seçili ekiple sınırlıdır
            found = list(session.scalars(select(Test).where(among(Test.id, body.test_ids))))
            if len(found) != len(set(body.test_ids)):
                raise LookupError("test bulunamadı")
            runs = retention.delete_tests(session, user.username, found)
        retention.remove_artifacts(artifacts, runs)
        return {"deleted": len(found)}

    def reviewed(session, test: Test) -> str:
        try:
            return repository.content_stamp(session, test)
        except ValueError:  # eksik tablo veya blok: sayfa açılır, onay reddedilir
            return ""

    @api.get("/api/tests/{test_id}")
    def test_detail(test_id: int, user: User = require("viewer")):
        with db.begin() as session:
            test = session.get(Test, test_id)
            if not test:
                raise LookupError("test bulunamadı")
            return {"id": test.id, "code": test_code(test.id), "name": test.name, "version": test.versions[-1].number,
                    "project": test.product.name if test.product else "", "team_id": test.project_id,
                    "quarantine": {"allowed_days": config.quarantine_days, "reason": test.quarantine_reason,
                                   "until": test.quarantine_until if repository.quarantined(test) else None},
                    "approval": approval(session, test), "content": reviewed(session, test),
                    "source": test.versions[-1].source,
                    # ekran adının güncel hâli testtedir (sürüm metni değiştirilmez)
                    "case": {**load_yaml(test.versions[-1].source), **({"screen": test.screen} if test.screen else {})}}

    @api.put("/api/tests/{test_id}/quarantine")
    def quarantine(test_id: int, body: Quarantine, user: User = require("admin")):
        try:
            with db.begin() as session:
                test = repository.quarantine(session, user.username, test_id, body.days, body.reason,
                                             config.quarantine_days)
                return {"until": test.quarantine_until}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @api.post("/api/convert")
    def convert(body: Conversion, user: User = require("viewer")):
        """Form görünümü ↔ YAML. Doğrulama kayıt sırasında yapılır."""
        try:
            if body.case is not None:
                # boş ön koşul / temizlik bölümleri YAML'a yazılmaz
                return {"source": to_yaml({k: v for k, v in body.case.items() if v != [] or k not in ("setup", "teardown")})}
            return {"case": load_yaml(body.source or "")}
        except (ValueError, YAMLError):
            raise HTTPException(422, "YAML okunamadı") from None

    def save(body: TestSource, user: User, test_id: int | None):
        try:
            with db.begin() as session:
                return {"id": repository.save_test(session, body.source, user.username, test_id, body.project).id}
        except ValidationError as exc:
            raise HTTPException(422, "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())) from None
        except (ValueError, YAMLError) as exc:
            raise HTTPException(422, str(exc).splitlines()[0]) from None

    @api.post("/api/tests", status_code=201)
    def create_test(body: TestSource, user: User = require("designer")):
        return save(body, user, None)

    @api.put("/api/tests/{test_id}")
    def update_test(test_id: int, body: TestSource, user: User = require("designer")):
        return save(body, user, test_id)

    @api.post("/api/tests/{test_id}/approve")
    def approve(test_id: int, body: Approval, user: User = require("designer")):
        try:
            with db.begin() as session:
                repository.approve(session, user.username, test_id, body.version, body.content)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return {"ok": True}

    return api
