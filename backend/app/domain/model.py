"""Test modeli. Bilinmeyen alan veya eylem reddedilir."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.values import SECRET


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Target(Strict):
    role: str | None = None
    name: str | None = None
    label: str | None = None
    text: str | None = None
    test_id: str | None = None

    @model_validator(mode="after")
    def one_strategy(self):
        if sum(bool(v) for v in (self.role, self.label, self.text, self.test_id)) != 1:
            raise ValueError("target: role, label, text, test_id alanlarından tam biri gerekli")
        if self.name and not self.role:
            raise ValueError("target: name yalnızca role ile kullanılır")
        return self

    def describe(self) -> str:
        return " ".join(f"{k}={v!r}" for k, v in self.model_dump(exclude_none=True).items())


class Step(Strict):
    action: Literal["goto", "fill", "click", "assert_visible", "assert_text", "use"]
    url: str | None = None
    target: Target | None = None
    value: str | None = None

    @model_validator(mode="after")
    def fields_match_action(self):
        needed = {"goto": {"url"}, "fill": {"target", "value"}, "click": {"target"},
                  "assert_visible": {"target"}, "assert_text": {"target", "value"},
                  "use": {"value"}}[self.action]  # use: adım bloğu adı
        given = {k for k in ("url", "target", "value") if getattr(self, k) is not None}
        if needed != given:
            raise ValueError(f"{self.action}: gerekli alanlar {sorted(needed)}, verilen {sorted(given)}")
        visible = [self.url, self.target and self.target.describe(),
                   self.value if self.action != "fill" else None]
        if any(text and SECRET.search(text) for text in visible):
            raise ValueError("sır yalnızca fill adımının value alanında kullanılabilir")
        return self


class TestCase(Strict):
    __test__ = False  # pytest bunu test sınıfı sanmasın
    name: str
    screen: str = Field(default="", max_length=100)  # ekran / modül
    tags: list[Annotated[str, Field(max_length=40)]] = Field(default=[], max_length=20)
    steps: list[Step]
    teardown: list[Step] = []  # test geçse de kalsa da çalışır; sonucu değiştirmez
    # Her satır ayrı bir koşumdur; sütun adları adımlarda {{ad}} olarak kullanılır.
    data: list[dict[str, str]] = Field(default=[], max_length=200)

    @field_validator("data", mode="before")
    @classmethod
    def cells_as_text(cls, rows):
        if not isinstance(rows, list):
            return rows
        return [{str(k): str(v) for k, v in r.items()} if isinstance(r, dict) else r for r in rows]

    @model_validator(mode="after")
    def check_data(self):
        for row in self.data:
            if row.keys() != self.data[0].keys():
                raise ValueError("veri satırlarının sütunları aynı olmalı")
            if "base_url" in row or not all(name.isidentifier() for name in row):
                raise ValueError("veri sütun adı geçersiz (harf/rakam/_ ; base_url olamaz)")
        return self

    @model_validator(mode="after")
    def has_assertion(self):
        if not any(s.action.startswith("assert_") for s in self.steps):
            raise ValueError("testte en az bir assert adımı olmalı")
        return self


class StepResult(Strict):
    number: int
    description: str
    passed: bool
    error: str | None = None
    screenshot: str | None = None
    healed: str | None = None  # asıl hedef bulunamadıysa kullanılan yedek seçici
