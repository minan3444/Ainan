"""Altın veri seti: cümleden üretilen taslağı beklenen adımlarla karşılaştırır (model kalitesi ölçümü)."""
import time
from collections.abc import Callable
from pathlib import Path

import yaml

from app.application import heal
from app.application.generate import PROMPT_VERSION, draft_test
from app.domain.model import Step, Target
from app.domain.page import interactive_summary

GOLDEN = Path(__file__).parent / "golden.yaml"


def signature(step: Step) -> str:
    """Adımın karşılaştırılan özü: eylem ve hedefin adı. Yazılan değerler karşılaştırılmaz."""
    target = step.target
    what = (target.name or target.label or target.text or target.test_id or target.css) if target else (
        step.value if step.action == "assert_url" else "")
    return f"{step.action} {what or ''}".strip().casefold()


RATE_WAITS = (20, 40, 60)  # saniye


def patient(complete: Callable[[str, str], str], busy: type[Exception],
            sleep: Callable[[float], None] = time.sleep) -> Callable[[str, str], str]:
    """Hız sınırına (429) takılan ölçüm isteği bekleyip yeniden denenir."""
    def ask(system: str, user: str, *image: bytes) -> str:
        for wait in RATE_WAITS:
            try:
                return complete(system, user, *image)
            except busy as exc:
                if "429" not in str(exc):
                    raise
                sleep(wait)
        return complete(system, user, *image)
    return ask


def evaluate(complete: Callable[[str, str], str], golden: Path = GOLDEN,
             progress: Callable[[str], None] = lambda line: None) -> dict:
    data = yaml.safe_load(golden.read_text(encoding="utf-8"))
    results = []
    for number, case in enumerate(data["cases"], 1):
        expected = case["expect"]  # "reject" ya da adım listesi
        try:
            steps = draft_test(complete, case["sentence"], data["pages"][case["page"]]).steps
            actual = [signature(s) for s in steps]
            passed = expected != "reject" and actual == [e.casefold() for e in expected]
        except ValueError:  # model geçerli (ve sayfayla tutarlı) taslak veremedi
            actual, passed = "reject", expected == "reject"
        results.append({"sentence": case["sentence"], "passed": passed, "expected": expected, "actual": actual})
        progress(f"{number}/{len(data['cases'])} {'✓' if passed else '✗'} {case['sentence']}")
    return {"prompt": PROMPT_VERSION, "total": len(results),
            "passed": sum(r["passed"] for r in results), "cases": results}


def evaluate_healing(complete: Callable[[str, str], str], golden: Path = GOLDEN) -> dict:
    """Öneri doğruluğu: beklenen öğeyi (veya "uygun öğe yok"u) bulma oranı."""
    data = yaml.safe_load(golden.read_text(encoding="utf-8"))
    passed = 0
    for case in data["healing"]:
        expected = case["expect"] and Target.model_validate(case["expect"])
        try:
            found, _ = heal.propose(complete, case["action"], Target.model_validate(case["old"]),
                                    interactive_summary(data["pages"][case["page"]]))
        except ValueError:
            continue
        passed += (found and found.target) == expected
    return {"prompt": heal.PROMPT_VERSION, "total": len(data["healing"]), "passed": passed}
