"""Genel adımlar: yeni pencere, uyarı kutusu, iframe, işaret kutusu ve ek doğrulamalar."""
import dataclasses
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from app.adapters.running.runners.web import WebRunner
from app.domain.failure import likely_cause
from app.adapters.ops.config import load_config
from app.adapters.running.execution import execute
from app.domain.model import Step
from app.domain.policy import UrlPolicy

PAGES = {
    "/": """<title>Ana sayfa</title><button onclick="window.open('/giris')">Bireysel Giriş</button>
<label><input type="checkbox">Beni hatırla</label><button disabled>Pasif</button>
<button onclick="this.textContent = confirm('Emin misiniz?') ? 'Onaylandı' : 'Vazgeçildi'">Sil</button>
<iframe id="kutu" src="/ic"></iframe><li>a</li><li>b</li>""",
    "/giris": """<title>Giriş ekranı</title><label>Kullanıcı <input></label>
<button onclick="alert('Lütfen parolanızı giriniz.')">Devam</button>""",
    "/ic": "<p>İçerideki yazı</p>",
}


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        body = ('<meta charset="utf-8">' + PAGES.get(self.path, "")).encode()
        self.send_response(202 if self.path == "/robot" else 200)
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


def run(site, tmp_path, steps):
    source = f'name: genel\nsteps:\n  - {{action: goto, url: "http://{site}/"}}\n{steps}'
    config = dataclasses.replace(load_config(), policy=UrlPolicy([site], []), timeout_ms=3000)
    seen = []
    status, *_ = execute({"source": source, "variables": {}, "blocks": {}, "row": 0, "known": {}},
                         config, tmp_path, seen.append)
    return status, seen


def test_new_window_and_alert_message(tmp_path, site):
    status, seen = run(site, tmp_path, """
  - {action: hover, target: {role: button, name: Bireysel Giriş}}
  - {action: click, target: {role: button, name: Bireysel Giriş}}
  - {action: switch_window, value: new}
  - {action: assert_title, value: Giriş ekranı}
  - {action: fill, target: {label: Kullanıcı}, value: deneme}
  - {action: click, target: {role: button, name: Devam}}
  - {action: assert_dialog, value: Lütfen parolanızı giriniz.}
  - {action: close_window}
  - {action: assert_title, value: Ana sayfa}
""")
    assert status == "passed", [s.error for s in seen if s.error]


def test_other_generic_steps(tmp_path, site):
    status, seen = run(site, tmp_path, """
  - {action: check, target: {label: Beni hatırla}}
  - {action: assert_checked, target: {label: Beni hatırla}}
  - {action: uncheck, target: {label: Beni hatırla}}
  - {action: assert_unchecked, target: {label: Beni hatırla}}
  - {action: assert_disabled, target: {role: button, name: Pasif}}
  - {action: assert_count, target: {css: li}, value: "2"}
  - {action: dialog_answer, value: accept}
  - {action: click, target: {role: button, name: Sil}}
  - {action: assert_visible, target: {role: button, name: Onaylandı}}
  - {action: switch_frame, value: "#kutu"}
  - {action: assert_visible, target: {text: İçerideki yazı}}
  - {action: switch_frame, value: main}
  - {action: reload}
  - {action: wait, value: "1"}
  - {action: assert_enabled, target: {role: button, name: Sil}}
""")
    assert status == "passed", [s.error for s in seen if s.error]


def test_missing_alert_fails(tmp_path, site):
    status, seen = run(site, tmp_path, "  - {action: assert_dialog, value: yok}\n")
    assert status == "failed" and seen[-1].error == "uyarı kutusu çıkmadı"


@pytest.mark.parametrize("bad", [{"action": "wait", "value": "900"}, {"action": "assert_count", "target": {"css": "li"}, "value": "x"}])
def test_bad_values_are_rejected(bad):
    with pytest.raises(ValueError):
        Step.model_validate(bad)


def test_field_whose_caption_is_not_linked_is_filled(tmp_path, site):
    PAGES["/form"] = """<table><tr><td><label>Kullanıcı Kodu</label></td><td><input type="hidden"><input id="a"></td></tr>
<tr><td>Şehir</td><td><select><option>Ankara</option><option>İzmir</option></select></td></tr></table>"""
    status, seen = run(site, tmp_path, """
  - {action: goto, url: "http://%s/form"}
  - {action: fill, target: {role: textbox, name: Kullanıcı Kodu}, value: abc}
  - {action: assert_value, target: {css: "#a"}, value: abc}
  - {action: fill, target: {text: Kullanıcı Kodu}, value: xyz}
  - {action: assert_value, target: {css: "#a"}, value: xyz}
  - {action: select, target: {label: Şehir}, value: İzmir}
""" % site)
    assert status == "passed", seen
    # taslak denetimi de aynı kutuyu bulur (koşumda dolan alan "görünmüyor" diye reddedilmez)
    config = dataclasses.replace(load_config(), policy=UrlPolicy([site], []), timeout_ms=1500)
    steps = [Step(action="fill", target={"label": "Şehir"}, value="x")]
    with WebRunner(config, tmp_path) as runner:
        assert runner.hidden_target(f"http://{site}/form", [steps[0].model_copy(update={"action": "select"})]) is None


def test_an_empty_robot_check_page_fails_the_first_step(tmp_path, site):
    seen = []
    config = dataclasses.replace(load_config(), policy=UrlPolicy([site], []), timeout_ms=1500)
    source = f'name: robot\nsteps:\n  - {{action: goto, url: "http://{site}/robot"}}\n  - {{action: assert_visible, target: {{text: x}}}}'
    status, *_ = execute({"source": source, "variables": {}, "blocks": {}, "row": 0, "known": {}},
                         config, tmp_path, seen.append)
    assert status == "failed" and "robot denetimi" in seen[0].error
    assert likely_cause(status, [seen[0].error]).startswith("Site otomatik tarayıcıyı engelledi")
