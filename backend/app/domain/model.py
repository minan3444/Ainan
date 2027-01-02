"""Test modeli. Bilinmeyen alan veya eylem reddedilir."""
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator, ValidationInfo

from app.domain.data_checks import check_read_only
from app.domain.values import SECRET, VARIABLE


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Target(Strict):
    role: str | None = None
    name: str | None = None
    label: str | None = None
    text: str | None = None
    test_id: str | None = None
    css: str | None = None  # etiketi ve rolü olmayan öğeler için son çare
    nth: int | None = Field(default=None, ge=0, le=999)  # birden çok eşleşmede sıra (0'dan)

    @model_validator(mode="after")
    def one_strategy(self):
        if sum(bool(v) for v in (self.role, self.label, self.text, self.test_id, self.css)) != 1:
            raise ValueError("target: role, label, text, test_id, css alanlarından tam biri gerekli")
        if self.name and not self.role:
            raise ValueError("target: name yalnızca role ile kullanılır")
        return self

    def describe(self) -> str:
        return " ".join(f"{k}={v!r}" for k, v in self.model_dump(exclude_none=True).items())


# eylem -> zorunlu alanlar
FIELDS = {"goto": {"url"}, "click": {"target"}, "hover": {"target"}, "fill": {"target", "value"},
          "select": {"target", "value"}, "press": {"target", "value"}, "upload": {"target", "value"},
          "assert_visible": {"target"}, "assert_hidden": {"target"}, "assert_text": {"target", "value"},
          "assert_url": {"value"}, "assert_screenshot": {"value"}, "assert_accessible": {"value"},
          "assert_response": {"url"}, "back": set(), "swipe": {"value"}, "use": {"value"},  # use: adım bloğu adı
          "double_click": {"target"}, "right_click": {"target"}, "check": {"target"}, "uncheck": {"target"},
          "scroll_to": {"target"}, "drag": {"target", "value"},  # value: bırakılacak öğenin yazısı
          "forward": set(), "reload": set(), "wait": {"value"},
          "switch_window": {"value"}, "close_window": set(), "switch_frame": {"value"},
          "dialog_answer": {"value"}, "assert_dialog": {"value"},
          "assert_enabled": {"target"}, "assert_disabled": {"target"}, "assert_checked": {"target"},
          "assert_unchecked": {"target"}, "assert_value": {"target", "value"},
          "assert_not_text": {"target", "value"}, "assert_count": {"target", "value"}, "assert_title": {"value"},
          "assert_number": {"target", "value"}, "assert_exact_text": {"target", "value"},
          "db_value": {"value"}}  # value: sorgu; source: bağlantı adı; save_as: sonucun değişken adı
# Sorgudan alınan {{ad}} yalnız bu adımların değerinde kullanılabilir: açıklama ve günlüklere değer sızmaz.
TAKES_SAVED = ("fill", "select", "assert_text", "assert_exact_text", "assert_not_text", "assert_value", "assert_number")
MAX_WAIT_SECONDS = 30
KEYS = ("Enter", "Tab", "Escape", "Space", "Backspace", "Delete", "Home", "End", "PageUp", "PageDown",
        "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight")


SWIPES = ("up", "down", "left", "right")
# Mobilde karşılığı olmayanlar senaryo kaydedilirken reddedilir, koşumda değil.
WEB_ONLY = set(FIELDS) - {"goto", "click", "fill", "press", "back", "swipe", "use",
                          "assert_visible", "assert_hidden", "assert_text", "assert_exact_text",
                          "db_value"}
IMPACTS = ("minor", "moderate", "serious", "critical")  # erişilebilirlik ihlal düzeyi
HTTP_ONLY = ("method", "body", "headers", "status")  # yalnız assert_response
HEADER_NAME = re.compile(r"[A-Za-z0-9-]{1,64}")
# Bu başlıklara değer elle yazılamaz; yalnız {{secret:ad}} (isterse Bearer / Basic / Token önekiyle).
SENSITIVE_HEADER = re.compile(r"(?i)authorization|cookie|token|secret|passw|api-?key")
SECRET_VALUE = re.compile(rf"(?:(?:Bearer|Basic|Token) )?{SECRET.pattern}")


class Step(Strict):
    action: Literal[tuple(FIELDS)]
    url: str | None = None
    target: Target | None = None
    value: str | None = None
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] | None = None  # boşsa GET
    body: str | None = Field(default=None, max_length=20_000)               # istek gövdesi
    headers: dict[str, Annotated[str, Field(max_length=2000)]] | None = Field(default=None, max_length=20)
    status: int | None = Field(default=None, ge=100, le=599)                # beklenen kod, boşsa 200
    optional: bool = False  # öğe yoksa atla (ör. her zaman çıkmayan açılır pencere)
    close_popups: bool = False  # goto: sayfada açılır pencere çıkarsa kapat
    source: str | None = Field(default=None, max_length=60)           # db_value: veritabanı bağlantısı
    save_as: str | None = Field(default=None, pattern=r"^[A-Za-z_]\w{0,39}$")  # db_value: {{ad}}

    @model_validator(mode="after")
    def text_checks_need_text(self):
        if self.action in CONTAINS and self.value is not None and not self.value.strip():
            raise ValueError("boş metinle doğrulama anlamsız: beklenen yazıyı girin")
        return self

    @model_validator(mode="after")
    def fields_match_action(self):
        needed = FIELDS[self.action]
        given = {k for k in ("url", "target", "value") if getattr(self, k) is not None}
        if self.action == "assert_response":
            given -= {"value"}  # isteğe bağlı: yanıtta geçmesi beklenen metin
        elif any(getattr(self, k) is not None for k in HTTP_ONLY):
            raise ValueError(f"{self.action}: {', '.join(HTTP_ONLY)} yalnız assert_response içindir")
        if needed != given:
            raise ValueError(f"{self.action}: gerekli alanlar {sorted(needed)}, verilen {sorted(given)}")
        if self.action == "db_value":
            if not self.source or not self.save_as:
                raise ValueError("db_value: veritabanı bağlantısı (source) ve değişken adı (save_as) gerekli")
            check_read_only(self.value)
        elif self.source or self.save_as:
            raise ValueError("source ve save_as yalnız db_value içindir")
        for name, value in (self.headers or {}).items():
            if not HEADER_NAME.fullmatch(name) or name.lower() in ("host", "content-length"):
                raise ValueError(f"başlık adı geçersiz: {name[:64]}")
            if "\n" in value or "\r" in value:
                raise ValueError(f"başlık tek satır olmalı: {name}")
            if SENSITIVE_HEADER.search(name) and not SECRET_VALUE.fullmatch(value):
                raise ValueError(f"{name}: değer elle yazılamaz, {{{{secret:ad}}}} kullanın")
        # gövde ve başlıkta sır olabilir: koşum anında, yalnız izinli siteye açılır
        visible = [self.url, self.target and self.target.describe(),
                   self.value if self.action != "fill" else None]
        if any(text and SECRET.search(text) for text in visible):
            raise ValueError("sır yalnızca fill adımının value alanında veya API isteğinin gövde / başlığında kullanılabilir")
        if self.optional and self.action not in ("click", "hover"):
            raise ValueError("yalnız tıklama ve üzerine gelme isteğe bağlı olabilir")
        if self.close_popups and self.action != "goto":
            raise ValueError("açılır pencereyi kapatma yalnız sayfaya git adımında seçilebilir")
        if self.action == "assert_accessible" and self.value not in IMPACTS:
            raise ValueError(f"assert_accessible: düzey şunlardan biri olmalı: {', '.join(IMPACTS)}")
        if self.action == "swipe" and self.value not in SWIPES:
            raise ValueError(f"swipe: yön şunlardan biri olmalı: {', '.join(SWIPES)}")
        if self.action == "wait" and not (self.value.isdecimal() and 1 <= int(self.value) <= MAX_WAIT_SECONDS):
            raise ValueError(f"wait: 1 ile {MAX_WAIT_SECONDS} arasında saniye yazın")
        if self.action == "assert_count" and not self.value.isdecimal():
            raise ValueError("assert_count: değer 0 veya daha büyük bir sayı olmalı")
        if self.action == "press" and self.value not in KEYS:
            raise ValueError(f"press: tuş şunlardan biri olmalı: {', '.join(KEYS)}")
        return self


def test_code(number: int) -> str:
    """Ekranda ve raporlarda görünen değişmez test kimliği."""
    return f"TC-{number:05d}"


ROW_NAME = "satir_adi"  # bu sütun doluysa koşum sonucunda satır bu adla görünür


# "İçerir" türü doğrulamalar: boş beklenen değer her zaman geçer. (Boş alan / boş hücre kontrolü
# "alanın değeri olmalı" ve "birebir aynı" ile yapılabilir.)
CONTAINS = ("assert_text", "assert_not_text", "assert_url", "assert_title", "assert_dialog")


def check_rows(rows: list[dict[str, str]]) -> None:
    """Teste özel ve ortak veri tablolarının ortak kuralı."""
    for row in rows:
        if row.keys() != rows[0].keys():
            raise ValueError("veri satırlarının sütunları aynı olmalı")
        if "base_url" in row or not all(name.isidentifier() for name in row):
            raise ValueError("veri sütun adı geçersiz (harf/rakam/_ ; boşluk ve base_url olamaz)")


class TestCase(Strict):
    __test__ = False  # pytest bunu test sınıfı sanmasın
    name: str
    screen: str = Field(default="", max_length=100)  # ekran / modül
    platform: Literal["web", "api", "android", "ios"] = "web"
    priority: Literal["P1", "P2", "P3"] = "P2"  # P1 kritik, P2 normal, P3 düşük
    account: str = Field(default="", max_length=40)  # test kullanıcısı havuzu (config: accounts)
    tags: list[Annotated[str, Field(max_length=40)]] = Field(default=[], max_length=20)
    requirements: list[Annotated[str, Field(max_length=40)]] = Field(default=[], max_length=20)  # ör. KRD-12
    setup: list[Step] = []  # ön koşul: burada kalınırsa test adımları koşmaz, sonuç "hata"dır
    steps: list[Step]
    teardown: list[Step] = []  # test geçse de kalsa da çalışır; sonucu değiştirmez
    # Her satır ayrı bir koşumdur; sütun adları adımlarda {{ad}} olarak kullanılır.
    data: list[dict[str, str]] = Field(default=[], max_length=200)

    @model_validator(mode="after")
    def saved_values_are_defined_first(self):
        steps = [*self.setup, *self.steps, *self.teardown]
        names = {step.save_as for step in steps if step.save_as}
        known: set[str] = set()
        for step in steps:
            texts = [step.url, step.body, step.target and step.target.describe(), *(step.headers or {}).values()]
            if any(names & set(VARIABLE.findall(text)) for text in texts if text):
                raise ValueError("sorgudan alınan değer yalnız değer alanında kullanılabilir")
            used = names & set(VARIABLE.findall(step.value or ""))
            if used and step.action not in TAKES_SAVED:
                raise ValueError(f"{step.action}: sorgudan alınan değer bu adımda kullanılamaz")
            if used - known:
                raise ValueError(f"{{{{{sorted(used - known)[0]}}}}} henüz alınmadı: sorgu adımını öne taşıyın")
            if step.save_as:
                known.add(step.save_as)
        return self

    @field_validator("data", mode="before")
    @classmethod
    def cells_as_text(cls, rows):
        if not isinstance(rows, list):
            return rows
        return [{str(k): str(v) for k, v in r.items()} if isinstance(r, dict) else r for r in rows]

    @model_validator(mode="after")
    def check_data(self):
        check_rows(self.data)
        return self

    @model_validator(mode="after")
    def steps_fit_platform(self):
        if self.platform == "api":
            if any(s.action not in ("assert_response", "use") for s in self.setup + self.steps + self.teardown):
                raise ValueError("API senaryosunda yalnız \"API yanıtı doğru olmalı\" adımı kullanılabilir")
        elif self.platform != "web":
            for step in self.setup + self.steps + self.teardown:
                if step.close_popups:
                    raise ValueError(f"{self.platform} senaryosunda kullanılamaz: açılır pencereyi kapatma")
                if step.action in WEB_ONLY or (step.target and step.target.css):
                    raise ValueError(f"{self.platform} senaryosunda kullanılamaz: "
                                     f"{step.action if step.action in WEB_ONLY else 'css hedefi'}")
        return self

    @model_validator(mode="after")
    def has_assertion(self, info: ValidationInfo):
        # yapay zekâ taslağı doğrulamasız gelebilir; kaydetmek ve koşmak için yine gerekir
        if not (info.context or {}).get("draft") and not any(s.action.startswith("assert_") for s in self.steps):
            raise ValueError("testte en az bir assert adımı olmalı")
        return self


class StepResult(Strict):
    number: int
    description: str
    passed: bool
    error: str | None = None
    screenshot: str | None = None
    healed: str | None = None  # asıl hedef bulunamadıysa kullanılan yedek seçici
    target: dict | None = None  # öğe bulunamadıysa: aranan hedef ve maskeli sayfa özeti (öneri için)
    page: str | None = Field(default=None, max_length=6000)
    evidence: str | None = None  # kalan adımda: sayfanın konsol ve ağ hataları
