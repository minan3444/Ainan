"""Ortam, adım bloğu ve kullanıcı kayıtları (denetim izi ile)."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.access import audit, scope, security
from app.adapters.ops.files import load_yaml, to_yaml
from app.adapters.persistence.db import Batch, Block, DataTable, Environment, Plan, Product, Project, Run, Test, User, Suite
from app.domain.model import Step, check_rows


def _named(db: Session, model, item_id: int | None, name: str, team: int | None = None):
    item = model() if item_id is None else db.get(model, item_id)
    if not item:
        raise LookupError("kayıt bulunamadı")
    # Ekibe ait kayıtlarda ad ekip içinde, diğerlerinde (ortam) genelde tekildir.
    query = select(model).where(model.name == name).execution_options(all_teams=True)
    if hasattr(model, "project_id"):
        if item_id is None:
            item.project_id = team or new_item_team(db)
        query = query.where(model.project_id == item.project_id)
    other = db.scalar(query)
    if other and other.id != item_id:
        raise ValueError("bu ad zaten kullanılıyor")
    item.name = name
    return item


def _change_screens(db: Session, product: Product, screens: list[str], renamed: dict[str, str]) -> None:
    """Ekran adları testte metin olarak durur: ad değişikliği testlere ve set kurallarına taşınır,
    testlerde kullanılan bir ekran listeden çıkarılamaz."""
    tests = db.scalars(select(Test).where(Test.product_id == product.id)).all()
    kept = [renamed.get(t.screen, t.screen) for t in tests if t.screen]
    for screen in kept:
        if screen not in screens:
            raise ValueError(f'"{screen}" ekranı {kept.count(screen)} testte kullanılıyor; '
                             "önce o testlerin ekranını değiştirin")
    for suite in db.scalars(select(Suite).where(Suite.project_id == product.project_id, Suite.screen.in_(renamed))):
        if suite.product_id == product.id:
            suite.screen = renamed[suite.screen]
        elif suite.product_id is None:  # "tüm projeler" kuralı: öbür projeler eski adı kullanmayı sürdürebilir
            moved = [t.id for t in tests if t.screen == suite.screen and (not suite.tag or suite.tag in t.tags)]
            elsewhere = db.scalar(select(Test.id).where(Test.project_id == product.project_id, Test.screen == suite.screen,
                                                        Test.product_id.is_distinct_from(product.id)).limit(1))
            if elsewhere is None:
                suite.screen = renamed[suite.screen]
            else:
                suite.test_ids = sorted({*suite.test_ids, *moved})
    for test in tests:
        if test.screen in renamed:
            test.screen = renamed[test.screen]


def new_item_team(db: Session) -> int:
    """Yeni kaydın ekibi: seçili ekip; kapsam yoksa (CLI) ilk ekip."""
    if team := scope.writing.get():
        return team
    teams = db.scalars(select(Project.id).order_by(Project.id).limit(2)).all()
    if len(teams) == 1 or not scope.in_request.get():
        return teams[0]
    raise ValueError("önce bir ekip seçin")


def save_team(db: Session, actor: str, name: str, team_id: int | None = None) -> Project:
    """team_id verilirse ad değişir; kayıtlar ve üyelikler ekibe kimlikle bağlıdır."""
    name = name.strip()
    team = Project() if team_id is None else db.get(Project, team_id)
    if not team:
        raise LookupError("ekip bulunamadı")
    other = db.scalar(select(Project).where(Project.name == name))
    if other and other.id != team_id:
        raise ValueError("bu ekip zaten var")
    before, team.name = team.name, name
    db.add(team)
    db.flush()
    audit.record(db, actor, "team.created" if team_id is None else "team.renamed", team_id=team.id,
                 name=team.name, **({} if team_id is None else {"before": before}))
    return team


ADDRESS_SCHEMES = ("http://", "https://", "file://")


def save_environment(db: Session, actor: str, environment_id: int | None, name: str,
                     variables: dict[str, str]) -> Environment:
    if not variables.get("base_url", "").startswith(ADDRESS_SCHEMES):
        raise ValueError("base_url http(s) adresi olmalı")
    environment = _named(db, Environment, environment_id, name.strip())
    environment.variables = variables
    db.add(environment)
    db.flush()
    audit.record(db, actor, "environment.saved", environment_id=environment.id,
                 base_url=variables["base_url"])
    return environment


def delete_environment(db: Session, actor: str, environment_id: int) -> None:
    """Koşum veya plan kaydı olan ortam silinmez: geçmiş ve raporlar bozulmasın."""
    environment = db.get(Environment, environment_id)
    if not environment:
        raise LookupError("ortam bulunamadı")
    token = scope.visible.set(None)  # seçili ekipten bağımsız: başka ekibin kaydı da engeller
    try:
        for model, label in ((Plan, "plan"), (Batch, "toplu koşum"), (Run, "koşum")):
            if db.scalar(select(model.id).where(model.environment_id == environment_id).limit(1)):
                raise ValueError(f"bu ortamda {label} kaydı var; geçmiş korunduğu için silinemez")
    finally:
        scope.visible.reset(token)
    if db.scalar(select(func.count()).select_from(Environment)) == 1:
        raise ValueError("son ortam silinemez")
    # Kimlik yeniden kullanılırsa eski adres yeni ortama yapışmasın (her ekibin projesi temizlenir).
    token = scope.visible.set(None)
    try:
        for product in db.scalars(select(Product).where(Product.addresses.is_not(None))):
            product.addresses = {k: v for k, v in product.addresses.items() if k != str(environment_id)}
        db.flush()
    finally:
        scope.visible.reset(token)
    audit.record(db, actor, "environment.deleted", environment_id=environment.id, name=environment.name)
    db.delete(environment)


def save_block(db: Session, actor: str, block_id: int | None, name: str,
               steps: list[dict]) -> Block:
    parsed = [Step.model_validate(step) for step in steps]
    if any(step.action == "use" for step in parsed):
        raise ValueError("blok içinde başka blok kullanılamaz")
    existing = db.get(Block, block_id) if block_id is not None else None
    if existing and existing.name != name.strip():
        raise ValueError("blok adı değiştirilemez (senaryolar bu adla çağırır)")
    block = _named(db, Block, block_id, name.strip())
    new = [step.model_dump(exclude_none=True) for step in parsed]
    if new != block.steps:  # değiştirmeden kaydetmek yazarı silmesin (çift onay)
        block.steps, block.updated_by = new, actor
    db.add(block)
    db.flush()
    audit.record(db, actor, "block.saved", block_id=block.id, steps=len(parsed))
    return block


def save_table(db: Session, actor: str, table_id: int | None, name: str,
               rows: list[dict[str, str]]) -> DataTable:
    check_rows(rows)
    existing = db.get(DataTable, table_id) if table_id is not None else None
    if existing and existing.name != name.strip():
        raise ValueError("tablo adı değiştirilemez (testler bu adla kullanır)")
    table = _named(db, DataTable, table_id, name.strip())
    if rows != table.rows:
        table.rows, table.updated_by = rows, actor
    db.add(table)
    db.flush()
    audit.record(db, actor, "data_table.saved", table_id=table.id, rows=len(rows))
    return table


def delete_table(db: Session, actor: str, table_id: int) -> DataTable:
    table = db.get(DataTable, table_id)
    if not table:
        raise LookupError("tablo bulunamadı")
    used = [test.name for test in db.scalars(select(Test).where(Test.project_id == table.project_id))
            if load_yaml(test.versions[-1].source).get("data_table") == table.name]
    if used:
        raise ValueError(f"bu tabloyu {len(used)} test kullanıyor (ör. {used[0]}); önce testlerden kaldırın")
    audit.record(db, actor, "data_table.deleted", table_id=table.id, name=table.name)
    db.delete(table)
    return table


def table_named(db: Session, team: int, name: str) -> DataTable | None:
    return db.scalar(select(DataTable).where(DataTable.project_id == team, DataTable.name == name))


def with_table(db: Session, source: str, team: int, row: dict | None = None) -> str:
    """Test ortak tablo adı veriyorsa satırlar yerine konur; row verilirse yalnız o satır."""
    data = load_yaml(source)
    if "data_table" not in data:
        return source
    name = str(data.pop("data_table"))
    if data.get("data"):
        raise ValueError("testte hem ortak veri tablosu hem test verisi olamaz")
    if row is None:
        table = table_named(db, team, name)
        if not table:
            raise ValueError(f"ortak veri tablosu bulunamadı: {name}")
        data["data"] = table.rows
    else:
        data["data"] = [row]
    return to_yaml(data)


def save_product(db: Session, actor: str, product_id: int | None, name: str,
                 team_id: int | None = None, screens: list[str] | None = None,
                 renames: dict[str, str] | None = None,
                 addresses: dict[int, str] | None = None) -> Product:
    """team_id yalnız yeni projede kullanılır; screens verilmezse kayıtlı ekranlar korunur.

    renames: eski ekran adı -> yeni ad; testler ve set kuralları birlikte güncellenir."""
    if not name.strip():
        raise ValueError("proje adı boş olamaz")
    if product_id is None and team_id is not None:
        allowed = scope.visible.get()
        if (allowed is not None and team_id not in allowed) or not db.get(Project, team_id):
            raise ValueError("bu ekibe proje ekleyemezsiniz")
    product = _named(db, Product, product_id, name.strip(), team_id)
    renamed = {}
    if screens is not None:
        screens = list(dict.fromkeys(s.strip()[:100] for s in screens if s.strip()))
        if product_id is not None:
            renamed = {old: new.strip()[:100] for old, new in (renames or {}).items()
                       if new.strip() and new.strip() != old}
            _change_screens(db, product, screens, renamed)
        product.screens = screens
    if addresses is not None:
        product.addresses = _addresses(db, addresses)
    db.add(product)
    db.flush()
    audit.record(db, actor, "project.saved", project_id=product.id, name=product.name,
                 **({"renamed": renamed} if renamed else {}),
                 **({"addresses": product.addresses} if addresses is not None else {}))
    return product


def _addresses(db: Session, addresses: dict[int, str]) -> dict[str, str]:
    """Boş adres kaydedilmez. İzin listesi burada değil, koşum ve sayfa açılışında uygulanır."""
    found = {}
    for environment_id, url in addresses.items():
        url = url.strip()
        if not url:
            continue
        if not url.startswith(ADDRESS_SCHEMES) or len(url) > 500:
            raise ValueError("proje adresi http(s) ile başlamalı")
        if not db.get(Environment, environment_id):
            raise ValueError("ortam bulunamadı")
        found[str(environment_id)] = url
    return found


def delete_product(db: Session, actor: str, product_id: int) -> Product:
    """Testler silinmez; yalnız proje bağlantıları kalkar."""
    product = db.get(Product, product_id)
    if not product:
        raise LookupError("proje bulunamadı")
    for test in db.scalars(select(Test).where(Test.product_id == product_id)):
        test.product = None
    # Projesi silinen ekran kuralı kalkar (başka projelere genişlemesin); elle seçilenler kalır.
    for suite in db.scalars(select(Suite).where(Suite.product_id == product_id)):
        suite.screen, suite.tag, suite.product_id = "", "", None
    audit.record(db, actor, "project.deleted", project_id=product.id, name=product.name)
    db.delete(product)
    return product


def project_team(db: Session, name: str | None) -> int:
    """Yeni testin ekibi: seçili ekip; "Tüm ekiplerim"de adı yalnız bir ekipte olan projenin ekibi."""
    if not scope.writing.get() and name and name.strip():
        teams = db.scalars(select(Product.project_id).where(Product.name == name.strip()).distinct().limit(2)).all()
        if len(teams) == 1:
            return teams[0]
    return new_item_team(db)


def assign_product(db: Session, actor: str, test: Test, name: str) -> None:
    """Boş ad bağlantıyı kaldırır; ekipte olmayan ad yeni proje olarak eklenir."""
    name = name.strip()
    found = name and db.scalar(select(Product).where(Product.project_id == test.project_id,
                                                     Product.name == name))
    if name and not found:
        found = Product(project_id=test.project_id, name=name[:100])
        db.add(found)
        db.flush()
        audit.record(db, actor, "project.saved", project_id=found.id, name=found.name)
    test.product = found or None
    if found and test.screen and test.screen not in (found.screens or []):
        found.screens = [*(found.screens or []), test.screen]  # testte yazılan yeni ekran listeye girer


def add_user(db: Session, actor: str, username: str, password: str, role: str,
             teams: list[int] | None = None) -> User:
    user = security.create_user(db, username, password, role, teams)
    user.must_change_password = True  # parolayı yönetici de biliyor
    db.flush()
    audit.record(db, actor, "user.created", username=username, role=role)
    return user


def blocks_saved_by(db: Session, team: int, actor: str) -> set[str]:
    return set(db.scalars(select(Block.name).where(Block.project_id == team, Block.updated_by == actor)))


def block_steps(db: Session, team: int) -> dict[str, list]:
    return {block.name: block.steps
            for block in db.scalars(select(Block).where(Block.project_id == team))}
