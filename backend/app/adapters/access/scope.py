"""Ekip görünürlüğü. Süzme tek noktada: ORM sorguları (db.py) bu değerleri uygular.

visible: görülebilen ekipler (None = sınırsız: worker, CLI, tümünü gören yönetici)
writing: yeni kayıtların gideceği ekip (None = seçilmedi)
"""
from contextvars import ContextVar

visible: ContextVar[tuple[int, ...] | None] = ContextVar("visible", default=None)
writing: ContextVar[int | None] = ContextVar("writing", default=None)
in_request: ContextVar[bool] = ContextVar("in_request", default=False)


def use(teams: tuple[int, ...], selected: int | None, sees_all: bool) -> None:
    """İsteğin kapsamını ayarlar. selected izinli değilse yok sayılır."""
    in_request.set(True)
    if selected is not None and (sees_all or selected in teams):
        visible.set((selected,))
        writing.set(selected)
    else:
        visible.set(None if sees_all else teams)
        writing.set(teams[0] if len(teams) == 1 and not sees_all else None)
