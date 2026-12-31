"""Set, plan ve toplu koşum uç noktaları."""
from collections import Counter
from collections.abc import Callable
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import exists, false, func, not_, select
from sqlalchemy.orm import sessionmaker

from app.adapters.ops import report
from app.adapters.ops.config import Config
from app.adapters.running import agents
from app.adapters.persistence import planning
from app.adapters.persistence import library
from app.adapters.access import security
from app.adapters.persistence.db import Batch, Plan, Product, Run, Suite, Test, TestVersion, User, now
from app.api.views import Browser
from app.domain.model import test_code
from app.domain.values import MAX_TESTS

PAGE_SIZE = 25
Result = Literal["", "passed", "failed", "running", "cancelled"]


# Sonuç süzgeci -> koşum durumları
STATUSES = {"passed": ("passed",), "failed": ("failed", "error"),
            "running": ("queued", "running", "cancelling"), "cancelled": ("cancelled",)}


def paged(session, model, conditions: list, page: int, summary) -> dict:
    total = session.scalar(select(func.count(model.id)).where(*conditions))
    pages = max(1, -(-total // PAGE_SIZE))
    page = min(page, pages)
    query = (select(model).where(*conditions).order_by(model.created_at.desc(), model.id)
             .offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE))
    return {"total": total, "page": page, "pages": pages,
            "items": [summary(row) for row in session.scalars(query)]}


def matching_tests(session, text: str) -> list[int]:
    """Ad veya TC kimliğiyle arama. Büyük/küçük harf ve ı/i farkı aramayı kaçırmaz."""
    lower = lambda value: value.replace("İ", "i").replace("I", "i").replace("ı", "i").lower()
    wanted = lower(text.strip())
    code = text.strip().upper()
    return [key for key, name in session.execute(select(Test.id, Test.name))
            if wanted in lower(name) or code in test_code(key)][:1000]


class ProjectBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    team_id: int | None = None            # yalnız yeni projede
    screens: list[str] | None = Field(default=None, max_length=100)
    renames: dict[str, str] = Field(default={}, max_length=100)   # eski ekran adı -> yeni ad
    addresses: dict[int, str] | None = Field(default=None, max_length=20)  # ortam kimliği -> adres


def scope_of(tests: list) -> dict:
    """Listeleri süzmek için: testlerin ait olduğu projeler ve ekranlar."""
    return {"project_ids": sorted({t.product_id for t in tests if t.product_id}),
            "screens": sorted({t.screen for t in tests if t.screen})}


class SuiteBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    screen: str = Field(default="", max_length=100)
    tag: str = Field(default="", max_length=50)
    test_ids: list[int] = Field(default=[], max_length=MAX_TESTS)
    product_id: int | None = None        # ekran kuralının projesi


class PlanBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    environment_id: int
    suite_ids: list[int] = Field(min_length=1, max_length=200)
    run_time: str = Field(default="", pattern=r"^$|^([01]\d|2[0-3]):[0-5]\d$")
    run_days: list[Annotated[int, Field(ge=0, le=6)]] = Field(default=[], max_length=7)
    target: str = Field(default="", max_length=100)
    priorities: str = Field(default="", pattern=r"^$|^P[123](,P[123]){0,2}$")
    browser: Browser = ""


class QuickRun(BaseModel):
    """Seçili testlerden set kurar, plana ekler ve koşar."""
    name: str = Field(min_length=1, max_length=100)
    test_ids: list[int] = Field(min_length=1, max_length=MAX_TESTS)
    environment_id: int                   # yalnız yeni planda kullanılır
    plan_id: int | None = None            # boş: set adıyla yeni plan
    target: str = Field(default="", max_length=100)
    browser: Browser = ""


class SuiteRun(BaseModel):
    environment_id: int
    target: str = Field(default="", max_length=100)
    browser: Browser = ""


def router(db: sessionmaker, require: Callable, run_summary: Callable, config: Config) -> APIRouter:
    routes = APIRouter(prefix="/api")

    def write(action, *args):
        try:
            with db.begin() as session:
                return {"id": action(session, *args).id}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    def batch_summary(session, batch: Batch) -> dict:
        statuses = Counter(session.scalars(select(Run.status).where(Run.batch_id == batch.id)))
        return {"id": batch.id, "title": batch.title, "requested_by": batch.requested_by,
                "created_at": batch.created_at.isoformat() + "Z", "total": sum(statuses.values()),
                **{status: statuses[status] for status in
                   ("queued", "running", "cancelling", "passed", "failed", "error", "cancelled")}}

    @routes.get("/projects")
    def projects(user: User = require("viewer")):
        with db.begin() as session:
            tests = session.scalars(select(Test)).all()
            found = []
            for product in session.scalars(select(Product).order_by(Product.name)):
                own = [t for t in tests if t.product_id == product.id]
                found.append({"id": product.id, "team_id": product.project_id, "name": product.name,
                              "tests": len(own), "defined": product.screens or [],
                              "addresses": product.addresses or {},
                              "screens": sorted({*scope_of(own)["screens"], *(product.screens or [])})})
            return found

    def only_admin_moves_runs(body: ProjectBody, user: User) -> None:
        """Adres, onaylı testlerin nereye koşacağını belirler; ortam adresleri gibi yöneticidedir."""
        if body.addresses is not None and not security.has_role(user, "admin"):
            raise HTTPException(403, "proje adreslerini yalnız yönetici değiştirebilir")

    @routes.post("/projects", status_code=201)
    def create_project(body: ProjectBody, user: User = require("designer")):
        only_admin_moves_runs(body, user)
        return write(library.save_product, user.username, None, body.name, body.team_id, body.screens,
                     None, body.addresses)

    @routes.put("/projects/{project_id}")
    def rename_project(project_id: int, body: ProjectBody, user: User = require("designer")):
        only_admin_moves_runs(body, user)
        return write(library.save_product, user.username, project_id, body.name, None, body.screens, body.renames,
                     body.addresses)

    @routes.delete("/projects/{project_id}")
    def delete_project(project_id: int, user: User = require("designer")):
        return write(library.delete_product, user.username, project_id)

    @routes.get("/suites")
    def suites(user: User = require("viewer")):
        with db.begin() as session:
            found = []
            for s in session.scalars(select(Suite).order_by(Suite.name)):
                tests = planning.suite_tests(session, s)
                found.append({"id": s.id, "team_id": s.project_id, "name": s.name, "screen": s.screen, "product_id": s.product_id,
                              "tag": s.tag, "test_ids": s.test_ids, "count": len(tests), "member_ids": [t.id for t in tests], **scope_of(tests)})
            return found

    @routes.post("/suites", status_code=201)
    def create_suite(body: SuiteBody, user: User = require("designer")):
        return write(planning.save_suite, user.username, None, *body.model_dump().values())

    @routes.put("/suites/{suite_id}")
    def update_suite(suite_id: int, body: SuiteBody, user: User = require("designer")):
        return write(planning.save_suite, user.username, suite_id, *body.model_dump().values())

    @routes.delete("/suites/{suite_id}")
    def delete_suite(suite_id: int, user: User = require("designer")):
        return write(planning.delete_suite, user.username, suite_id)

    @routes.post("/suites/{suite_id}/runs", status_code=202)
    def run_suite(suite_id: int, body: SuiteRun, user: User = require("runner")):
        return write(planning.run_suite, user.username, suite_id, body.environment_id,
                     body.target, body.browser)

    @routes.get("/plans")
    def plans(user: User = require("viewer")):
        with db.begin() as session:
            suites = {s.id: planning.suite_tests(session, s) for s in session.scalars(select(Suite))}
            return [{"id": p.id, "team_id": p.project_id, "name": p.name, "environment_id": p.environment_id,
                     "suite_ids": p.suite_ids, "run_time": p.run_time or "",
                     "run_days": p.run_days, "target": p.target or "", "priorities": p.priorities or "",
                     "browser": p.browser or "",
                     **scope_of([t for key in p.suite_ids for t in suites.get(key, [])])}
                    for p in session.scalars(select(Plan).order_by(Plan.name))]

    @routes.post("/plans", status_code=201)
    def create_plan(body: PlanBody, user: User = require("designer")):
        return write(planning.save_plan, user.username, None, *body.model_dump().values())

    @routes.put("/plans/{plan_id}")
    def update_plan(plan_id: int, body: PlanBody, user: User = require("designer")):
        return write(planning.save_plan, user.username, plan_id, *body.model_dump().values())

    @routes.delete("/plans/{plan_id}")
    def delete_plan(plan_id: int, user: User = require("designer")):
        return write(planning.delete_plan, user.username, plan_id)

    @routes.post("/plans/{plan_id}/runs", status_code=202)
    def run_plan(plan_id: int, user: User = require("runner")):
        return write(planning.run_plan, user.username, plan_id)

    @routes.post("/quick-runs", status_code=202)
    def quick_run(body: QuickRun, user: User = require("designer")):
        # Tek işlem: koşum başlatılamazsa yarım kalmış set veya plan da oluşmaz.
        try:
            with db.begin() as session:
                batch = planning.quick_run(session, user.username, **body.model_dump())
                return {"id": batch.id}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @routes.get("/batches")
    def batches(user: User = require("viewer")):
        with db.begin() as session:
            query = select(Batch).order_by(Batch.created_at.desc()).limit(20)
            return [batch_summary(session, b) for b in session.scalars(query)]

    @routes.get("/history/batches")
    def batch_history(plan: int = 0, result: Result = "", days: int = Query(0, ge=0, le=3650),
                      page: int = Query(1, ge=1), user: User = require("viewer")):
        has = lambda *statuses: exists().where(Run.batch_id == Batch.id, Run.status.in_(statuses),
                                               Run.quarantined == false())
        running = exists().where(Run.batch_id == Batch.id, Run.status.in_(("queued", "running", "cancelling")))
        cancelled = exists().where(Run.batch_id == Batch.id, Run.status == "cancelled")
        failed = has("failed", "error")
        wanted = {"passed": [not_(failed), not_(running), not_(cancelled)], "failed": [failed],
                  "running": [running], "cancelled": [cancelled]}
        conditions = list(wanted.get(result, []))
        if plan:
            conditions.append(Batch.plan_id == plan)
        if days:
            conditions.append(Batch.created_at >= now() - timedelta(days=days))
        with db.begin() as session:
            return paged(session, Batch, conditions, page, lambda b: batch_summary(session, b))

    @routes.get("/history/runs")
    def run_history(q: str = Query("", max_length=200), result: Result = "",
                    days: int = Query(0, ge=0, le=3650), page: int = Query(1, ge=1),
                    user: User = require("viewer")):
        conditions = [Run.status.in_(STATUSES[result])] if result else []
        if days:
            conditions.append(Run.created_at >= now() - timedelta(days=days))
        with db.begin() as session:
            if q.strip():
                versions = select(TestVersion.id).where(TestVersion.test_id.in_(matching_tests(session, q)))
                conditions.append(Run.version_id.in_(versions))
            return paged(session, Run, conditions, page, run_summary)

    @routes.get("/batches/{batch_id}")
    def batch_detail(batch_id: str, page: int = Query(0, ge=0), result: Result = "",
                     q: str = Query("", max_length=200), user: User = require("viewer")):
        """page=0: bütün koşumlar. Sayılar her zaman grubun tamamınındır; "found" süzgece uyan."""
        with db.begin() as session:
            batch = session.get(Batch, batch_id)
            if not batch:
                raise LookupError("koşum grubu bulunamadı")
            conditions = [Run.batch_id == batch_id]
            if result:
                conditions.append(Run.status.in_(STATUSES[result]))
            if q.strip():
                versions = select(TestVersion.id).where(TestVersion.test_id.in_(matching_tests(session, q)))
                conditions.append(Run.version_id.in_(versions))
            found = session.scalar(select(func.count(Run.id)).where(*conditions))
            query = select(Run).where(*conditions).order_by(Run.version_id, Run.data_row, Run.created_at, Run.id)
            if page:
                page = min(page, max(1, -(-found // PAGE_SIZE)))
                query = query.offset((page - 1) * PAGE_SIZE).limit(PAGE_SIZE)
            waiting = session.execute(select(Run.status, Run.browser, Run.target).where(
                Run.batch_id == batch_id, Run.status == "queued", Run.browser.is_not(None)).distinct()).all()
            return {**batch_summary(session, batch), "found": found, "page": page,
                    "browser_warning": agents.browser_warning(session, config, waiting),
                    "runs": [run_summary(r) for r in session.scalars(query)]}

    @routes.get("/batches/{batch_id}/junit.xml")
    def batch_junit(batch_id: str, user: User = require("viewer")):
        with db.begin() as session:
            content = report.junit(session, batch_id)
        return Response(content, media_type="application/xml",
                        headers={"Content-Disposition": "attachment; filename=junit.xml"})

    return routes
