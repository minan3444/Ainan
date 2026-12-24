"""Eklentilerin içe aktarabileceği tek paket. Sürümlüdür; çekirdek içi değişebilir, bu değişmez."""
from collections.abc import Callable
from dataclasses import dataclass

API_VERSION = "1"


@dataclass(frozen=True)
class RunFinished:
    run_id: str
    test: str
    status: str          # passed | failed | error
    batch_id: str | None


class Registry:
    """Eklentinin register(registry) işlevine verilen kayıt noktası."""

    def __init__(self):
        self.run_listeners: list[Callable[[RunFinished], None]] = []

    def on_run_finished(self, listener: Callable[[RunFinished], None]) -> None:
        self.run_listeners.append(listener)
