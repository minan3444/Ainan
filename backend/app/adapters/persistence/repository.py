"""Test kaydetme ve koşum kuyruğu."""
import hashlib
import re
import uuid
from datetime import date, timedelta

import yaml
from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app.adapters.access import audit
from app.adapters.persistence import library
from app.adapters.persistence.db import AuditLock, Environment, Product, Project, Run, RunStep, Test, TestVersion, now
from app.adapters.ops.files import expand, load_yaml, parse_test
from app.domain.model import ROW_NAME
from app.domain.values import CHANNELS, VARIABLE

LEASE, MAX_ATTEMPTS = timedelta(minutes=10), 2


def seed(db: Session, demo_url: str) -> None:
    if not db.scalar(select(Project).limit(1)):
        db.add(Project(name="Varsayılan"))
        db.flush()
    if not db.scalar(select(Environment).limit(1)):
        db.add(Environment(name="demo", variables={"base_url": demo_url}))


def save_test(db: Session, source: str, actor: str, test_id: int | None = None,
              project: str | None = None) -> Test:
    """Yapıyı doğrular ve yeni sürüm ekler. Değişkenler koşum anında çözülür."""
    current = db.get(Test, test_id) if test_id is not None else None
    if test_id is not None and not current:
        raise LookupError("test bulunamadı")
    team = current.project_id if current else library.project_team(db, project)
    blocks = library.block_steps(db, team)
    filled = library.with_table(db, source, team)
    used = str(expand(load_yaml(filled), blocks))
    placeholders = {name: "x" for name in VARIABLE.findall(used)}
    saved = set(re.findall(r"""save_as['"]?\s*:\s*['"]?([A-Za-z_]\w*)""", used))
    case = parse_test(filled, {k: v for k, v in placeholders.items() if k not in saved}, blocks=blocks)
    if test_id is None:
        test = Test(project_id=team, name=case.name)
        db.add(test)
    else:
        test = current
        test.name = case.name
    test.screen = case.screen.strip()
    test.priority, test.platform = case.priority, case.platform
    test.tags = sorted({tag.strip() for tag in case.tags if tag.strip()})
    test.requirements = sorted({r.strip().upper() for r in case.requirements if r.strip()})
    if project is not None:  # None: dokunma
        library.assign_product(db, actor, test, project)
    number = test.versions[-1].number + 1 if test.versions else 1
    test.versions.append(TestVersion(number=number, source=source, created_by=actor))
    db.flush()
    audit.record(db, actor, "test.saved", test_id=test.id, version=number)
    return test


def runnable(db: Session, test: Test) -> TestVersion | None:
    """Çift onay açıksa en son ONAYLI sürüm, değilse en son sürüm."""
    if not db.info.get("four_eyes"):
        return test.versions[-1]
    return next((v for v in reversed(test.versions) if v.approved_by), None)


def source_of(db: Session, version: TestVersion) -> str:
    return version.approved_source if db.info.get("four_eyes") else version.source


def _frozen(db: Session, test: Test, source: str) -> str:
    """Onaylanacak metin: ortak veri tablosu ve adım blokları yerine konmuş hâli."""
    filled = library.with_table(db, source, test.project_id)
    expanded = expand(load_yaml(filled), library.block_steps(db, test.project_id))
    return yaml.safe_dump(expanded, allow_unicode=True, sort_keys=False)


def _digest(frozen: str) -> str:
    return hashlib.sha256(frozen.encode()).hexdigest()


def content_stamp(db: Session, test: Test) -> str:
    """İnceleyenin gördüğü içeriğin parmak izi; onayda aynı olmalı."""
    return _digest(_frozen(db, test, test.versions[-1].source))


def approve(db: Session, actor: str, test_id: int, number: int, stamp: str) -> Test:
    """Son sürümü onaylar. Yazan kendisi onaylayamaz; bloklar o anki haliyle sabitlenir."""
    test = db.get(Test, test_id)
    if not test:
        raise LookupError("test bulunamadı")
    version = test.versions[-1]
    if version.number != number:
        raise ValueError("test bu arada değişti; son sürümü inceleyin")
    if version.created_by == actor:
        raise ValueError("kendi değişikliğinizi onaylayamazsınız")
    written = load_yaml(version.source)
    used = {step.get("value") for section in ("setup", "steps", "teardown")
            for step in written.get(section) or [] if step.get("action") == "use"}
    if used & library.blocks_saved_by(db, test.project_id, actor):
        raise ValueError("testin adım bloğunu en son siz değiştirdiniz; başka biri onaylamalı")
    name = written.get("data_table")
    table = name and library.table_named(db, test.project_id, str(name))
    if table and table.updated_by == actor:
        raise ValueError("testin veri tablosunu en son siz değiştirdiniz; başka biri onaylamalı")
    frozen = _frozen(db, test, version.source)  # tek okuma: karşılaştırılan ve saklanan metin aynı
    if _digest(frozen) != stamp:
        raise ValueError("testin veri tablosu veya adım bloğu bu arada değişti; sayfayı yenileyip tekrar inceleyin")
    version.approved_by = actor
    version.approved_source = frozen  # onayda tablo ve bloklar sabitlenir
    audit.record(db, actor, "test.approved", test_id=test_id, version=number)
    return test


def quarantined(test: Test) -> bool:
    return bool(test.quarantine_until and test.quarantine_until >= date.today().isoformat())


def quarantine(db: Session, actor: str, test_id: int, days: int, reason: str, limit: int) -> Test:
    """days=0 karantinayı kaldırır. Süre dolunca kendiliğinden biter."""
    test = db.get(Test, test_id)
    if not test:
        raise LookupError("test bulunamadı")
    if days and not limit:
        raise ValueError("karantina kapalı (config/tap.yaml: quarantine_days)")
    if days > limit:
        raise ValueError(f"en çok {limit} gün verilebilir")
    if days and len(reason.strip()) < 5:
        raise ValueError("gerekçe yazın (en az 5 karakter)")
    test.quarantine_until = (date.today() + timedelta(days=days - 1)).isoformat() if days else None
    test.quarantine_reason = reason.strip() if days else None
    audit.record(db, actor, "test.quarantined" if days else "test.released", test_id=test_id,
                 until=test.quarantine_until, reason=test.quarantine_reason)
    return test


def enqueue(db: Session, test_id: int, environment_id: int, actor: str,
            browser: str = "") -> list[Run]:
    """Veri satırı olan testte her satır için bir koşum kuyruğa girer."""
    return enqueue_many(db, [test_id], environment_id, actor, browser)


def enqueue_many(db: Session, test_ids: list[int], environment_id: int, actor: str,
                 browser: str = "") -> list[Run]:
    """Testleri sırayla kuyruğa alır; denetim kaydı tek seferde yazılır."""
    runs = [run for test_id in test_ids for run in _runs_of(db, test_id, environment_id, actor, browser)]
    db.add_all(runs)
    audit.record_many(db, actor, "run.queued",
                      [{"run_id": run.id, "test_id": test_id} for test_id, run in
                       ((run.version.test_id, run) for run in runs)])
    return runs


def _runs_of(db: Session, test_id: int, environment_id: int, actor: str, browser: str) -> list[Run]:
    test = db.get(Test, test_id)
    environment = db.get(Environment, environment_id)
    if not test or not environment:
        raise LookupError("test veya ortam bulunamadı")
    version = runnable(db, test)
    if not version:
        raise ValueError(f"onaylı sürüm yok: {test.name}")
    original = load_yaml(source_of(db, version))
    shared = "data_table" in original
    definition = load_yaml(library.with_table(db, source_of(db, version), test.project_id)) if shared else original
    rows = definition.get("data") or []
    platform = definition.get("platform", "web")
    browser = browser or environment.variables.get("browser", "")  # koşumda seçilen ortamdakinden önce gelir
    if platform != "web" or browser not in CHANNELS:
        browser = None
    return [Run(id=uuid.uuid4().hex, version=version, environment_id=environment_id,
                project_id=test.project_id, quarantined=quarantined(test),
                account_pool=definition.get("account") or None,
                requested_by=actor, data_row=row, platform=platform, browser=browser,
                data_label=(str(values.get(ROW_NAME) or "")[:100] or None) if values else None,
                data_values=values if shared else None)
            for row, values in (enumerate(rows) if rows else [(None, None)])]


def definition_of(db: Session, run: Run) -> tuple[str, int]:
    """Koşulacak metin ve satır sırası."""
    source = source_of(db, run.version)
    if run.data_values is not None and "data_table" in load_yaml(source):
        return library.with_table(db, source, run.project_id, run.data_values), 0
    return source, run.data_row or 0


def cancel(db: Session, actor: str, runs: list[Run]) -> int:
    """Sıradaki koşum hemen iptal olur. Süren koşum "iptal ediliyor" olur; koşan makine
    elindeki adım bitince durur. Bitmiş koşuma dokunulmaz. Döner: iptal edilen sayısı."""
    message, count = f"{actor} tarafından iptal edildi", 0
    for run in runs:
        def move(old: str, **values) -> int:  # koşullu: bu arada durum değişmiş olabilir
            return db.execute(update(Run).where(Run.id == run.id, Run.status == old)
                              .values(error=message, **values)).rowcount
        if move("queued", status="cancelled", finished_at=now()) or move("running", status="cancelling"):
            audit.record(db, actor, "run.cancelled", run_id=run.id)
            count += 1
    return count


def finish(db: Session, run_id: str, status: str, error: str | None, tries: int) -> str:
    """Sonucu yazar; bu arada iptal istendiyse sonuç "iptal" olur. Döner: geçerli durum."""
    done = {"finished_at": now(), "tries": tries}
    if db.execute(update(Run).where(Run.id == run_id, Run.status == "running")
                  .values(status=status, error=error, **done)).rowcount:
        return status
    db.execute(update(Run).where(Run.id == run_id, Run.status == "cancelling")
               .values(status="cancelled", **done))
    return "cancelled"


def environment_variables(environment: Environment, product: Product | None, defaults: dict) -> dict:
    """Ortamın değişkenleri; projenin o ortam için adresi varsa base_url odur."""
    variables = {**defaults, **environment.variables}
    address = product and (product.addresses or {}).get(str(environment.id))
    if address:
        variables["base_url"] = address
    return variables


def variables_of(run: Run, defaults: dict) -> dict:
    """Koşumun değişkenleri; koşum için seçilmiş tarayıcı ortamdakinin yerine geçer."""
    variables = environment_variables(run.environment, run.version.test.product, defaults)
    if run.browser:
        variables["browser"] = run.browser
    elif variables.get("browser") in CHANNELS:  # sıraya girdikten sonra eklendi: makine eşleşmesi yapılmadı
        del variables["browser"]
    return variables


def account_of(run: Run, accounts: dict) -> dict | None:
    """Koşuma ayrılan kullanıcı: ad ve parolanın SIR ADI (parola değil)."""
    return next(({"user": user, "password": secret} for user, secret in accounts.get(run.account_pool, ())
                 if user == run.account), None)


def claim_next(db: Session, targets: tuple[str, ...] = ("",),
               agent_id: int | None = None,
               platforms: list[str] | None = None,
               accounts: dict | None = None,
               browsers: list[str] | None = None) -> Run | None:
    """Yarım kalan işleri geri alır, sıradakini işaretler."""
    stale = select(Run).where(Run.status.in_(("running", "cancelling")), Run.lease_until < now())
    for run in db.scalars(stale):
        if run.status == "cancelling":  # durması istenen makine kayboldu
            run.status, run.finished_at = "cancelled", now()
        elif run.attempts < MAX_ATTEMPTS:
            run.status, run.agent_id = "queued", None
            run.steps.clear()
        else:
            run.status, run.finished_at = "error", now()
            run.error = "koşum iki kez yarım kaldı"
    db.flush()
    # Koşullu güncelleme: aynı işi iki worker alamaz (her veritabanında çalışır).
    wanted = Run.target.in_([t for t in targets if t])
    if "" in targets:  # Oracle boş metni NULL saklar
        wanted = or_(wanted, Run.target.is_(None), Run.target == "")
    accounts, busy = accounts or {}, {}
    if accounts:
        # Satır kilidi: iki worker aynı test kullanıcısını ayıramaz (işlem bitene kadar sürer).
        db.execute(update(AuditLock).where(AuditLock.id == 1).values(writes=AuditLock.writes + 1))
        for pool, user in db.execute(select(Run.account_pool, Run.account).where(
                Run.status.in_(("running", "cancelling")), Run.account.is_not(None))):
            busy.setdefault(pool, set()).add(user)
    full = [pool for pool, entries in accounts.items()
            if entries and {user for user, _ in entries} <= busy.get(pool, set())]
    platforms = list(platforms or ["web"])
    if "web" in platforms:  # API testi için tarayıcı bile gerekmez; web koşan herkes alır
        platforms.append("api")
    queued = select(Run.id).where(or_(Run.account_pool.is_(None), Run.account_pool.not_in(full)),
                                  Run.status == "queued", wanted, Run.platform.in_(platforms),
                                  or_(Run.browser.is_(None), Run.browser == "",
                                      Run.browser.in_(browsers or []))).order_by(
        Run.created_at).limit(5)
    for run_id in db.scalars(queued).all():
        taken = db.execute(update(Run).where(Run.id == run_id, Run.status == "queued").values(
            status="running", attempts=Run.attempts + 1, lease_until=now() + LEASE,
            started_at=now(),
            agent_id=agent_id))
        if taken.rowcount == 1:
            run = db.get(Run, run_id, populate_existing=True)
            run.account = next((user for user, _ in accounts.get(run.account_pool, ())
                                if user not in busy.get(run.account_pool, set())), None)
            return run
    return None


def save_step(db: Session, run_id: str, fields: dict) -> None:
    """İlk adım yeniden geldiyse test baştan deneniyor: eski adımlar silinir."""
    if fields["number"] == 1:
        db.execute(delete(RunStep).where(RunStep.run_id == run_id))
    db.merge(RunStep(run_id=run_id, **fields))
