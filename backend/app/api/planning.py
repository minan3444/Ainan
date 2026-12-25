"""Set, plan ve toplu koşum uç noktaları."""
from collections import Counter
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.adapters import planning, report
from app.adapters import library
from app.adapters.db import Batch, Plan, Product, Run, Suite, Test, User


class ProjectBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)


def scope_of(tests: list) -> dict:
    """Listeleri süzmek için: testlerin ait olduğu projeler ve ekranlar."""
    return {"project_ids": sorted({t.product_id for t in tests if t.product_id}),
            "screens": sorted({t.screen for t in tests if t.screen})}


class SuiteBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    screen: str = Field(default="", max_length=100)
    tag: str = Field(default="", max_length=50)
    test_ids: list[int] = Field(default=[], max_length=2000)


class PlanBody(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    environment_id: int
    suite_ids: list[int] = Field(min_length=1, max_length=200)
    run_time: str = Field(default="", pattern=r"^$|^([01]\d|2[0-3]):[0-5]\d$")
    run_days: list[Annotated[int, Field(ge=0, le=6)]] = Field(default=[], max_length=7)
    target: str = Field(default="", max_length=100)


class SuiteRun(BaseModel):
    environment_id: int
    target: str = Field(default="", max_length=100)


def router(db: sessionmaker, require: Callable, run_summary: Callable) -> APIRouter:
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
                   ("queued", "running", "passed", "failed", "error")}}

    @routes.get("/projects")
    def projects(user: User = require("viewer")):
        with db.begin() as session:
            tests = session.scalars(select(Test)).all()
            found = []
            for product in session.scalars(select(Product).order_by(Product.name)):
                own = [t for t in tests if t.product_id == product.id]
                found.append({"id": product.id, "team_id": product.project_id, "name": product.name,
                              "tests": len(own), "screens": scope_of(own)["screens"]})
            return found

    @routes.post("/projects", status_code=201)
    def create_project(body: ProjectBody, user: User = require("designer")):
        return write(library.save_product, user.username, None, body.name)

    @routes.put("/projects/{project_id}")
    def rename_project(project_id: int, body: ProjectBody, user: User = require("designer")):
        return write(library.save_product, user.username, project_id, body.name)

    @routes.delete("/projects/{project_id}")
    def delete_project(project_id: int, user: User = require("designer")):
        return write(library.delete_product, user.username, project_id)

    @routes.get("/suites")
    def suites(user: User = require("viewer")):
        with db.begin() as session:
            found = []
            for s in session.scalars(select(Suite).order_by(Suite.name)):
                tests = planning.suite_tests(session, s)
                found.append({"id": s.id, "team_id": s.project_id, "name": s.name, "screen": s.screen,
                              "tag": s.tag, "test_ids": s.test_ids, "count": len(tests), **scope_of(tests)})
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
                     body.target)

    @routes.get("/plans")
    def plans(user: User = require("viewer")):
        with db.begin() as session:
            suites = {s.id: planning.suite_tests(session, s) for s in session.scalars(select(Suite))}
            return [{"id": p.id, "team_id": p.project_id, "name": p.name, "environment_id": p.environment_id,
                     "suite_ids": p.suite_ids, "run_time": p.run_time or "",
                     "run_days": p.run_days, "target": p.target or "",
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

    @routes.get("/batches")
    def batches(user: User = require("viewer")):
        with db.begin() as session:
            query = select(Batch).order_by(Batch.created_at.desc()).limit(20)
            return [batch_summary(session, b) for b in session.scalars(query)]

    @routes.get("/batches/{batch_id}")
    def batch_detail(batch_id: str, user: User = require("viewer")):
        with db.begin() as session:
            batch = session.get(Batch, batch_id)
            if not batch:
                raise LookupError("koşum grubu bulunamadı")
            runs = session.scalars(select(Run).where(Run.batch_id == batch_id)
                                   .order_by(Run.created_at)).all()
            return {**batch_summary(session, batch), "runs": [run_summary(r) for r in runs]}

    @routes.get("/batches/{batch_id}/junit.xml")
    def batch_junit(batch_id: str, user: User = require("viewer")):
        with db.begin() as session:
            content = report.junit(session, batch_id)
        return Response(content, media_type="application/xml",
                        headers={"Content-Disposition": "attachment; filename=junit.xml"})

    return routes
