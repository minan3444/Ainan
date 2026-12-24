"""Toplu koşum raporu: CI araçlarının okuduğu JUnit XML."""
from xml.etree import ElementTree as xml

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.db import Batch, Run


def junit(db: Session, batch_id: str) -> str:
    batch = db.get(Batch, batch_id)
    if not batch:
        raise LookupError("koşum grubu bulunamadı")
    runs = db.scalars(select(Run).where(Run.batch_id == batch_id).order_by(Run.created_at)).all()
    count = lambda *statuses: str(sum(r.status in statuses for r in runs))
    not_run = batch.skipped or []  # koşulmayan senaryo başarı sayılmaz
    suite = xml.Element("testsuite", name=batch.title, tests=str(len(runs) + len(not_run)),
                        failures=str(sum(r.status == "failed" for r in runs) + len(not_run)), errors=count("error"),
                        skipped=count("queued", "running"))
    for run in runs:
        test = run.version.test
        name = test.name if run.data_row is None else f"{test.name} [satır {run.data_row + 1}]"
        seconds = (run.finished_at - run.created_at).total_seconds() if run.finished_at else 0
        case = xml.SubElement(suite, "testcase", name=name, classname=test.screen or "genel",
                              time=f"{seconds:.1f}")
        if run.status == "failed":
            step = next((s for s in run.steps if not s.passed), None)
            message = f"{step.number}. {step.description}: {step.error}" if step else "test kaldı"
            xml.SubElement(case, "failure", message=message)
        elif run.status == "error":
            xml.SubElement(case, "error", message=run.error or "hata")
        elif run.status != "passed":
            xml.SubElement(case, "skipped", message="henüz tamamlanmadı")
    for name in not_run:
        case = xml.SubElement(suite, "testcase", name=name, classname="atlanan")
        xml.SubElement(case, "failure", message="onaylı sürümü yok, koşulmadı")
    return xml.tostring(suite, encoding="unicode", xml_declaration=True)
