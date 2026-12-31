"""Taslak uç noktaları: cümleden / gereksinim metninden taslak ve kuru koşum. Hiçbiri kaydetmez."""
import dataclasses
import re
import time

from fastapi import APIRouter, HTTPException
from playwright.sync_api import Error as BrowserError
from pydantic import BaseModel, Field
from sqlalchemy import select
from yaml import YAMLError

from app.adapters.access import audit
from app.adapters.persistence import library, proposals, repository
from app.adapters.persistence.db import Environment, Product, User
from app.adapters.ops.config import Config
from app.adapters.ops.files import parse_test, to_yaml
from app.adapters.ops.logs import log
from app.adapters.assistant.llm import LLMError
from app.adapters.running.runners.web import WebRunner
from app.application.generate import (MissingElement, PROMPT_VERSION, SPLIT_VERSION, draft_test, first_elements,
                                      read_images, split_requirements)


PAGE_SECONDS = 300  # aynı sayfanın özeti bu süre boyunca yeniden okunmaz
BUSY = ("HTTP 503", "HTTP 529")  # sağlayıcı geçici olarak meşgul


def patient(complete):
    """Sağlayıcı meşgulse bir kez daha dener."""
    def ask(system: str, user: str, *image: bytes) -> str:
        try:
            return complete(system, user, *image)
        except LLMError as exc:
            if not any(code in str(exc) for code in BUSY):
                raise
            time.sleep(2)
        try:
            return complete(system, user, *image)
        except LLMError as exc:
            raise LLMError(f"yapay zekâ sağlayıcısı şu an meşgul; birazdan yeniden deneyin ({exc})") from None
    return ask


class DraftRequest(BaseModel):
    sentence: str = Field(min_length=5, max_length=2000)
    environment_id: int
    project_id: int | None = None   # projenin o ortam için adresi varsa sayfa oradan okunur


class RequirementText(BaseModel):
    text: str = Field(min_length=20, max_length=8000)
    environment_id: int
    project_id: int | None = None


class DryRun(BaseModel):
    source: str = Field(max_length=50_000)
    environment_id: int
    project_id: int | None = None


def router(db, require, provider, config: Config, artifacts) -> APIRouter:
    routes = APIRouter(prefix="/api/drafts")
    pages: dict[tuple[str, bool], tuple[float, tuple]] = {}  # (adres, görüntülü) -> (okunma anı, sayfa)

    def environment_of(session, environment_id: int) -> Environment:
        environment = session.get(Environment, environment_id)
        if not environment:
            raise LookupError("ortam bulunamadı")
        return environment

    def variables_for(session, environment: Environment, project_id: int | None) -> dict:
        product = project_id and session.scalar(select(Product).where(Product.id == project_id))
        if project_id and not product:
            raise LookupError("proje bulunamadı")
        return repository.environment_variables(environment, product, config.variables)

    def address(environment_id: int, project_id: int | None) -> str:
        with db.begin() as session:
            return variables_for(session, environment_of(session, environment_id), project_id).get("base_url", "")

    def verifier(url: str):
        def verify(case):
            try:
                with WebRunner(config, artifacts / "drafts") as runner:
                    hidden = runner.hidden_target(url, first_elements(case))
            except BrowserError:
                return  # sayfa şu an açılamıyorsa taslak engellenmez; kuru koşum yine gösterir
            if hidden:
                raise ValueError(f"sayfada görünmüyor: {hidden}")
        return verify

    def read_page(url: str, images: bool) -> tuple[str, list, int]:
        """Sayfa özeti, adsız öğeler ve kapatılan açılır pencere sayısı."""
        if (cached := pages.get((url, images))) and time.monotonic() - cached[0] < PAGE_SECONDS and config.policy.allows(url):
            return cached[1]
        try:
            with WebRunner(config, artifacts / "drafts") as runner:
                runner.want_images = images
                found = (runner.describe_page(url), runner.unnamed, runner.popups_closed)
                pages[url, images] = (time.monotonic(), found)
                return found
        except PermissionError as exc:
            raise HTTPException(422, str(exc)) from None
        except BrowserError as exc:
            # yalnız durum / ağ kodu gösterilir: Playwright günlüğü adres ve ayrıntı içerir
            found = re.search(r"sayfa \d+ döndürdü|net::\w+|Timeout", str(exc))
            reason = {"Timeout": "zaman aşımı"}.get(found[0], found[0]) if found else "bağlantı kurulamadı"
            if reason == "sayfa 202 döndürdü":
                reason += (" (site otomatik tarayıcıya asıl sayfayı vermedi; robot koruması olabilir. "
                           "Yeniden deneyin ya da kurumunuzun test ortamını kullanın)")
            raise HTTPException(422, f"ortamın sayfası açılamadı: {reason}") from None

    def record(user: User, model: str, prompt: str, ok: bool):
        with db.begin() as session:
            proposals.decision(session, user.username, "draft", model, prompt, "proposed" if ok else "invalid")

    def draft(model, sentence: str, seen: tuple, url: str) -> dict:
        """Önce yalnız metinle denenir; bulunamazsa ve ayar açıksa adsız öğelerin görüntüsü okutulur."""
        page, unnamed, popups_closed = seen
        ask, verify = patient(model.complete), verifier(url)
        report: dict = {}
        try:
            case = draft_test(ask, sentence, page, unnamed, verify, report)
        except ValueError as exc:
            if not any(item.image for item in unnamed):
                raise
            failed(exc, page)
            case = draft_test(ask, sentence, page, read_images(ask, unnamed), verify, report)
        data = case.model_dump(exclude_none=True, exclude_defaults=True)
        if popups_closed:  # sayfayı okurken kapatılan pencere koşumda da kapatılır
            for step in [s for part in ("setup", "steps", "teardown") for s in data.get(part, [])]:
                if step["action"] == "goto":
                    step["close_popups"] = True
        return {"source": to_yaml(data), "case": data, **report}

    def where(environment_id: int, url: str) -> str:
        """Kullanıcı cümleye site adı yazsa da okunan sayfa, seçili proje ve ortamınkidir."""
        with db.begin() as session:
            name = environment_of(session, environment_id).name
        return (f"Yalnız seçili ortamın sayfasına bakıldı ({name}: {url}). Başka bir site için "
                "o adresin projesini veya ortamını seçin.")

    def failed(exc: ValueError, page: str):
        """Cümle ve girilen değerler yazılmaz; doğrulama iletisi değer taşıyabildiği için yalnız eksik öğe adı."""
        missing = re.sub(r"\d{4,}", "***", str(exc)) if isinstance(exc, MissingElement) else None
        log.warning("draft_failed", extra={"data": {"reason": type(exc).__name__, "missing": missing,
                                                     "page_chars": len(page), "page_cut": len(page) >= 8000}})

    @routes.post("")
    def create_draft(body: DraftRequest, user: User = require("designer")):
        model, found = provider(), None
        url = address(body.environment_id, body.project_id)
        seen = read_page(url, model.vision)
        page = seen[0]
        try:
            found = draft(model, body.sentence, seen, url)
        except MissingElement as exc:
            failed(exc, page)
            raise HTTPException(422, f"{exc}. {where(body.environment_id, url)} Buton yazı yerine resimse "
                                     "yöneticiniz Entegrasyonlar > Yapay zekâ ekranından görüntüden "
                                     "okumayı açabilir.") from None
        except ValueError as exc:
            failed(exc, page)
            raise HTTPException(422, str(exc)) from None
        finally:
            record(user, model.model, PROMPT_VERSION, bool(found))
        return found

    @routes.post("/scenarios")
    def create_drafts(body: RequirementText, user: User = require("designer")):
        model, sentences = provider(), []
        url = address(body.environment_id, body.project_id)
        seen = read_page(url, model.vision)
        page = seen[0]
        try:
            sentences = split_requirements(patient(model.complete), body.text)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        finally:
            record(user, model.model, SPLIT_VERSION, bool(sentences))
        results = []
        for sentence in sentences:  # biri üretilemezse ötekiler yine gelir
            found = None
            try:
                found = draft(model, sentence, seen, url)
                results.append({"sentence": sentence, **found})
            except ValueError as exc:
                failed(exc, page)
                results.append({"sentence": sentence, "error": str(exc)})
            finally:
                record(user, model.model, PROMPT_VERSION, bool(found))
        return {"drafts": results}

    @routes.post("/check")
    def check_draft(body: DryRun, user: User = require("designer")):
        with db.begin() as session:
            environment = environment_of(session, body.environment_id)
            variables = variables_for(session, environment, body.project_id)
            team = library.new_item_team(session)
            blocks = library.block_steps(session, team)
            audit.record(session, user.username, "test.dry_run", environment_id=environment.id)
        try:
            with db.begin() as session:
                body.source = library.with_table(session, body.source, team)
            case = parse_test(body.source, variables, blocks=blocks)
            if case.platform != "web":
                raise ValueError("kuru koşum yalnız web senaryolarında")
            browser = variables.get("browser", "")  # koşumla aynı tarayıcıda denensin
            local = dataclasses.replace(config, variables={**config.variables, "browser": browser})
            with WebRunner(local, artifacts / "drafts") as runner:
                return {"steps": runner.check(case.setup + case.steps)}
        except (ValueError, YAMLError) as exc:
            raise HTTPException(422, str(exc).splitlines()[0]) from None
        except BrowserError:
            raise HTTPException(422, "tarayıcı başlatılamadı") from None

    return routes
