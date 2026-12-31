"""CLAUDE.md kuralları: katman sınırları, LLM kütüphanesinin yeri ve depoda sır olmaması."""
import ast
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[3]
APP = ROOT / "backend" / "app"
LLM_SDKS = ("anthropic", "openai", "google.genai", "google.generativeai")
SECRET_SHAPES = re.compile(
    rb"AIza[0-9A-Za-z_\-]{20,}|sk-ant-[A-Za-z0-9_\-]{20,}|sk-[A-Za-z0-9]{32,}|AKIA[0-9A-Z]{16}"
    rb"|ghp_[A-Za-z0-9]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")


def imports(path: Path) -> set[str]:
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def uses(found: set[str], prefixes) -> set[str]:
    return {name for name in found for p in prefixes if name == p or name.startswith(p + ".")}


def test_llm_sdk_is_imported_only_by_its_adapter():
    users = {p.relative_to(APP).as_posix() for p in APP.rglob("*.py") if uses(imports(p), LLM_SDKS)}
    assert users == {"adapters/assistant/llm.py"}


@pytest.mark.parametrize("layer,forbidden", [
    ("domain", ("app.application", "app.adapters", "app.api", "sqlalchemy", "fastapi", "playwright")),
    ("application", ("app.adapters", "app.api", "sqlalchemy", "fastapi")),
    ("adapters", ("app.api",)),
])
def test_layers_do_not_reach_outward(layer, forbidden):
    broken = {p.name: found for p in (APP / layer).rglob("*.py") if (found := uses(imports(p), forbidden))}
    assert not broken


def test_tracked_files_hold_no_secrets():
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    if listed.returncode:
        pytest.skip("git deposu değil")
    leaks = [name for name in listed.stdout.decode().split("\0")
             if name and (ROOT / name).is_file() and SECRET_SHAPES.search((ROOT / name).read_bytes())]
    assert not leaks  # içerik yazdırılmaz


def test_tracked_text_files_are_utf8():
    """pip ve Linux araçları başka kodlamayı okuyamaz."""
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True)
    if listed.returncode:
        pytest.skip("git deposu değil")
    broken = []
    for name in listed.stdout.decode().split("\0"):
        path = ROOT / name
        if name and path.is_file() and path.suffix not in (".png", ".jpg", ".pdf", ".xlsx", ".docx", ".pptx"):
            try:
                path.read_bytes().decode("utf-8")
            except UnicodeDecodeError:
                broken.append(name)
    assert not broken
