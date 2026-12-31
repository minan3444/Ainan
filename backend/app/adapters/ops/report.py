"""Koşum raporları: CI için JUnit XML, insanlar ve denetçi için tek dosyalık HTML."""
import base64
from html import escape
from pathlib import Path
from xml.etree import ElementTree as xml

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.access import audit
from app.adapters.persistence.db import Batch, Run, now
from app.domain.failure import likely_cause
from app.domain.model import test_code
from app.application.run_test import PRECONDITION
from app.domain.values import row_name

STATUS = {"queued": "Sırada", "running": "Koşuyor", "passed": "Geçti", "failed": "Kaldı", "error": "Hata",
          "cancelling": "İptal ediliyor", "cancelled": "İptal"}
STYLE = """body{font:14px/1.5 "Segoe UI",system-ui,sans-serif;max-width:900px;margin:24px auto;padding:0 16px;color:#111}
table{border-collapse:collapse;width:100%;margin:8px 0}td,th{border:1px solid #ccc;padding:5px 8px;text-align:left}
th{background:#f2f2f2}.passed{color:#157f4b}.failed,.error{color:#b3261e}section{border-top:2px solid #333;margin-top:28px}
img{max-width:100%;border:1px solid #ccc;margin:6px 0}@media print{section{break-inside:avoid-page}}"""


def _when(moment) -> str:
    return f"{moment:%d.%m.%Y %H:%M:%S} UTC" if moment else "—"


def _table(rows: list[tuple[str, str]]) -> str:
    return "<table>" + "".join(f"<tr><th>{escape(k)}</th><td>{escape(str(v))}</td></tr>" for k, v in rows) + "</table>"


def _image(path: str | None, artifacts: Path, number: int) -> str:
    if not path:
        return ""
    file = Path(path).resolve()
    if not file.is_relative_to(artifacts.resolve()):
        return ""
    if not file.is_file():
        return "<p><i>Ekran görüntüsü saklama süresi dolduğu için silinmiş.</i></p>"
    data = base64.b64encode(file.read_bytes()).decode()
    return f'<img alt="Adım {number}" src="data:image/png;base64,{data}">'


def _run(run: Run, artifacts: Path, every_image: bool) -> str:
    version = run.version
    errors = [run.error, *(s.error for s in run.steps if not s.passed)]
    cause = likely_cause(run.status, errors, run.tries)
    facts = [("Koşum no", run.id), ("Senaryo sürümü", f"v{version.number}"),
             ("Ekran", version.test.screen or "—"), ("Ortam", run.environment.name),
             ("Koşumu başlatan", run.requested_by), ("Oluşturulma", _when(run.created_at)),
             ("Bitiş", _when(run.finished_at)), ("Deneme sayısı", run.tries),
             ("Sürümü yazan", f"{version.created_by} ({_when(version.created_at)})"),
             ("Sürümü onaylayan", version.approved_by or "onay kaydı yok")]
    if run.data_row is not None:
        facts.insert(3, ("Veri satırı", row_name(run.data_row, run.data_label)))
    if run.quarantined:
        facts.append(("Karantina", "Bu koşum karantinadaydı; kalması kapıyı düşürmez"))
    if run.error:
        facts.append(("Hata", run.error))
    if any(s.healed for s in run.steps):
        facts.append(("İyileştirmeyi kontrol eden", run.reviewed_by or "BEKLİYOR: yedek seçici kullanıldı"))
    if run.cause:
        facts.append(("Neden (kullanıcı belirledi)", run.cause))
    elif cause:
        facts.append(("Olası neden (öneri)", cause))
    status = PRECONDITION if (run.error or "").startswith(PRECONDITION) else STATUS[run.status]
    title = f"{test_code(version.test_id)} · {escape(version.test.name)} — {status}"
    parts = [f'<section><h2 class="{run.status}">{title}</h2>', _table(facts), "<ol>"]
    for step in run.steps:
        parts.append(f'<li class="{"passed" if step.passed else "failed"}">{"✓" if step.passed else "✗"} {escape(step.description)}')
        if step.error:
            parts.append(f"<br>{escape(step.error)}")
        if step.healed:
            parts.append(f"<br>Yedek seçici kullanıldı: {escape(step.healed)}")
        if every_image or not step.passed or step is run.steps[-1]:
            parts.append(_image(step.screenshot, artifacts, step.number))
        parts.append("</li>")
    return "".join(parts) + "</ol></section>"


def evidence(db: Session, actor: str, artifacts: Path, *, run_id: str | None = None,
             batch_id: str | None = None) -> str:
    """Kim onayladı, kim koştu, ne oldu: dışarıya bağlantısı olmayan tek HTML dosyası."""
    if run_id:
        run = db.get(Run, run_id)
        if not run:
            raise LookupError("koşum bulunamadı")
        runs, skipped, title = [run], [], run.version.test.name
    else:
        batch = db.get(Batch, batch_id)
        if not batch:
            raise LookupError("koşum grubu bulunamadı")
        runs = list(db.scalars(select(Run).where(Run.batch_id == batch_id).order_by(Run.created_at)))
        skipped, title = list(batch.skipped or []), batch.title
    audit.record(db, actor, "report.created", run_id=run_id, batch_id=batch_id)
    intact = audit.verify(db)
    summary = [("Raporu alan", actor), ("Rapor zamanı", _when(now())), ("Toplam koşum", len(runs)),
               *((name, sum(r.status == key for r in runs)) for key, name in STATUS.items()
                 if any(r.status == key for r in runs)),
               ("Koşulmayan (onaysız)", ", ".join(skipped) or "yok"),
               ("Denetim kaydı zinciri", "bütün" if intact else "BOZUK: kayıtlar sonradan değiştirilmiş")]
    body = "".join(_run(run, artifacts, every_image=bool(run_id)) for run in runs)
    return (f'<!doctype html><html lang="tr"><head><meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'">'
            f"<title>{escape(title)}</title><style>{STYLE}</style></head><body>"
            f"<h1>Ainan koşum raporu: {escape(title)}</h1>{_table(summary)}"
            f"<p>Bu dosya ekran görüntüleri içerebilir; kurumunuzun veri paylaşım kurallarına göre saklayın.</p>"
            f"{body}</body></html>")


def passes(runs: list[Run], skipped: list) -> bool:
    """Kapı: karantinadakiler dışında her koşum geçmeli, hiçbir senaryo atlanmamalı ve
    en az bir gerçek geçiş olmalı."""
    return (not skipped and any(r.status == "passed" for r in runs)
            and all(r.status == "passed" or r.quarantined for r in runs)
            and all(r.status in ("passed", "failed", "error") for r in runs))


def junit(db: Session, batch_id: str) -> str:
    batch = db.get(Batch, batch_id)
    if not batch:
        raise LookupError("koşum grubu bulunamadı")
    runs = db.scalars(select(Run).where(Run.batch_id == batch_id).order_by(Run.created_at)).all()
    count = lambda *statuses: str(sum(r.status in statuses and not excused(r) for r in runs))
    excused = lambda r: r.quarantined and r.status in ("failed", "error")
    not_run = batch.skipped or []  # koşulmayan senaryo başarı sayılmaz
    suite = xml.Element("testsuite", name=batch.title, tests=str(len(runs) + len(not_run)),
                        failures=str(sum(r.status == "failed" and not excused(r) for r in runs) + len(not_run)), errors=count("error", "cancelled"),
                        skipped=str(sum(r.status in ("queued", "running", "cancelling") or excused(r) for r in runs)))
    for run in runs:
        test = run.version.test
        name = f"{test_code(test.id)} {test.name}"
        if run.data_row is not None:
            name = f"{name} [satır {row_name(run.data_row, run.data_label)}]"
        seconds = (run.finished_at - run.created_at).total_seconds() if run.finished_at else 0
        case = xml.SubElement(suite, "testcase", name=name, classname=test.screen or "genel",
                              time=f"{seconds:.1f}")
        if excused(run):
            xml.SubElement(case, "skipped", message="karantinada: kaldı, kapıyı düşürmez")
        elif run.status == "failed":
            step = next((s for s in run.steps if not s.passed), None)
            message = f"{step.number}. {step.description}: {step.error}" if step else "test kaldı"
            xml.SubElement(case, "failure", message=message)
        elif run.status == "cancelled":  # koşulmadı sayılır, pipeline geçmez
            xml.SubElement(case, "error", message=run.error or "iptal edildi")
        elif run.status == "error":
            xml.SubElement(case, "error", message=run.error or "hata")
        elif run.status != "passed":
            xml.SubElement(case, "skipped", message="henüz tamamlanmadı")
    for name in not_run:
        case = xml.SubElement(suite, "testcase", name=name, classname="atlanan")
        xml.SubElement(case, "failure", message="onaylı sürümü yok, koşulmadı")
    return xml.tostring(suite, encoding="unicode", xml_declaration=True)
