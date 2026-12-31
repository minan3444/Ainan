"""Ekran denemesinde bulunan hatalar: belirsiz hedef iletisi ve açılamayan sayfanın nedeni."""
import dataclasses
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from playwright.sync_api import Error

from app.adapters.ops.config import load_config
from app.adapters.running.execution import execute
from app.adapters.running.runners.web import WebRunner
from app.domain.failure import likely_cause
from app.domain.model import Step
from app.domain.policy import UrlPolicy


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'<meta charset="utf-8"><p>Vadesiz Hesap</p><p>Vadesiz Hesap</p>'
        self.send_response({"/": 200, "/robot": 202}.get(self.path, 403))
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def site():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield f"127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join()
    server.server_close()


def config_for(host):
    return dataclasses.replace(load_config(), policy=UrlPolicy([host], []), timeout_ms=1500)


def test_ambiguous_target_is_explained_in_turkish(tmp_path, site):
    source = f"""name: belirsiz
steps:
  - {{action: goto, url: "http://{site}/"}}
  - {{action: assert_visible, target: {{text: Vadesiz Hesap}}}}
"""
    seen = []
    status, *_ = execute({"source": source, "variables": {}, "blocks": {}, "row": 0, "known": {}},
                         config_for(site), tmp_path, seen.append)
    assert status == "failed" and "2 öğe eşleşti" in seen[-1].error and "strict" not in seen[-1].error
    assert likely_cause(status, [seen[-1].error]) == "Seçici belirsiz"


def test_error_page_is_not_read_for_drafting(tmp_path, site):
    with WebRunner(config_for(site), tmp_path) as runner:
        assert "Vadesiz" in runner.describe_page(f"http://{site}/")
        with pytest.raises(Error, match="sayfa 403 döndürdü"):
            runner.describe_page(f"http://{site}/yasak")
        # robot denetimi (202): taslak bu sayfadan üretilmez, taslak doğrulaması da bu yüzden reddetmez
        with pytest.raises(Error, match="sayfa 202 döndürdü"):
            runner.describe_page(f"http://{site}/robot")
        step = Step(action="assert_visible", target={"text": "Vadesiz Hesap"})
        assert runner.hidden_target(f"http://{site}/robot", [step]) is None
