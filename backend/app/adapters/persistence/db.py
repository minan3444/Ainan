"""Veritabanı modelleri ve bağlantı. Tipler SQLite, PostgreSQL, SQL Server, MySQL, Oracle'da aynı davranır."""
import json
from datetime import datetime, timezone
from pathlib import Path

from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import (DateTime, ForeignKey, bindparam, or_, Identity, Unicode, UnicodeText, UniqueConstraint,
                        create_engine, event, false, true)
from sqlalchemy.dialects import mssql, mysql, oracle
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import (DeclarativeBase, Mapped, Session, mapped_column, relationship,
                            sessionmaker, with_loader_criteria)
from sqlalchemy.types import TypeDecorator

from app.adapters.access import scope


def now() -> datetime:
    """UTC, saat dilimsiz (SQLite dilim saklamaz)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Mikrosaniye korunmalı: denetim zinciri özeti zamanı da kapsar.
Timestamp = (DateTime().with_variant(mssql.DATETIME2(), "mssql")
             .with_variant(mysql.DATETIME(fsp=6), "mysql", "mariadb")
             .with_variant(oracle.TIMESTAMP(), "oracle"))


class JsonText(TypeDecorator):
    """JSON'u metin olarak saklar (her veritabanında aynı)."""
    impl = UnicodeText
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value is None else json.dumps(value, ensure_ascii=False)

    def process_result_value(self, value, dialect):
        return None if value is None else json.loads(value)


class LongJson(JsonText):
    """Binlerce kimlik tutabilen sütunlar; MySQL'de TEXT 64 KB ile sınırlıdır."""
    impl = UnicodeText().with_variant(mysql.LONGTEXT(), "mysql", "mariadb")
    cache_ok = True


class ShortJson(JsonText):
    """Varsayılan değer gereken kısa listeler (MySQL uzun metne varsayılan veremez)."""
    impl = Unicode(1000)
    cache_ok = True


class Label(TypeDecorator):
    """Boş olabilen kısa metin. Oracle boş metni NULL sayar; uygulama hep "" görür."""
    impl = Unicode
    cache_ok = True

    def process_result_value(self, value, dialect):
        return value or ""


class Base(DeclarativeBase):
    type_annotation_map = {datetime: Timestamp}


def key_column():
    return mapped_column(Identity(), primary_key=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = key_column()
    username: Mapped[str] = mapped_column(Unicode(64), unique=True)
    password_hash: Mapped[str] = mapped_column(Unicode(200))
    role: Mapped[str] = mapped_column(Unicode(16))
    failed_logins: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None]
    active: Mapped[bool] = mapped_column(default=True, server_default=true())
    source: Mapped[str] = mapped_column(Unicode(10), default="local", server_default="local")
    must_change_password: Mapped[bool] = mapped_column(default=False, server_default=false())


class LoginSession(Base):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(Unicode(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires_at: Mapped[datetime]
    user: Mapped[User] = relationship()


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(100), unique=True)


class Environment(Base):
    __tablename__ = "environments"
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(100), unique=True)
    variables: Mapped[dict] = mapped_column(JsonText, default=dict)


class Product(Base):
    """Arayüzdeki "Proje": testlerin ait olduğu ürün. (projects tablosu ekiplerdir.)"""
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_products_team_name"),)
    project_id: Mapped[int] = mapped_column(default=1, server_default="1", index=True)
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(100))
    screens: Mapped[list | None] = mapped_column(JsonText)  # projeye tanımlanan ekran adları
    # ortam kimliği (yazı) -> bu projenin o ortamdaki adresi; yoksa ortamın adresi kullanılır
    # Şimdilik kullanılmıyor (projeye özel adres kaldırıldı); kayıtlı veri silinmesin diye sütun durur.
    addresses: Mapped[dict | None] = mapped_column(JsonText)


class Test(Base):
    __test__ = False
    __tablename__ = "tests"
    id: Mapped[int] = key_column()
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    name: Mapped[str] = mapped_column(Unicode(200))
    screen: Mapped[str] = mapped_column(Label(100), default="", server_default="", index=True,
                                        nullable=True)
    tags: Mapped[list] = mapped_column(ShortJson, default=list, server_default="[]")
    priority: Mapped[str] = mapped_column(Label(2), default="P2", server_default="P2", nullable=True)
    platform: Mapped[str] = mapped_column(Label(10), default="web", server_default="web", nullable=True)
    # Kararsız test karantinası: bu güne kadar (dahil) kalması kapıyı düşürmez
    quarantine_until: Mapped[str | None] = mapped_column(Label(10), nullable=True)
    quarantine_reason: Mapped[str | None] = mapped_column(Label(200), nullable=True)
    requirements: Mapped[list | None] = mapped_column(JsonText, nullable=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id", name="fk_tests_product"))
    product: Mapped[Product | None] = relationship()
    versions: Mapped[list["TestVersion"]] = relationship(order_by="TestVersion.number",
                                                         back_populates="test")


class TestVersion(Base):
    """Değiştirilmez: her kayıt yeni bir sürüm ekler."""
    __test__ = False
    __tablename__ = "test_versions"
    __table_args__ = (UniqueConstraint("test_id", "number"),)
    id: Mapped[int] = key_column()
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id"))
    number: Mapped[int]
    source: Mapped[str] = mapped_column(UnicodeText)
    created_by: Mapped[str] = mapped_column(Unicode(64))
    created_at: Mapped[datetime] = mapped_column(default=now)
    # Çift onay: onaylayan ve onay anındaki (bloklar açılmış) hali
    approved_by: Mapped[str | None] = mapped_column(Unicode(64))
    approved_source: Mapped[str | None] = mapped_column(UnicodeText)
    test: Mapped[Test] = relationship(back_populates="versions")


class Device(Base):
    """Uygulamadan eklenen mobil cihaz; tüm ekipler ortak kullanır."""
    __tablename__ = "devices"
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(100), unique=True)
    platform: Mapped[str] = mapped_column(Unicode(10))
    server: Mapped[str] = mapped_column(Unicode(300))
    capabilities: Mapped[dict] = mapped_column(JsonText)
    screenshots: Mapped[bool] = mapped_column(default=False, server_default=false())
    active: Mapped[bool] = mapped_column(default=True, server_default=true())


class Agent(Base):
    """Uzak makine (kind=agent) veya pipeline erişim anahtarı (kind=pipeline)."""
    __tablename__ = "agents"
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(100), unique=True)
    kind: Mapped[str] = mapped_column(Unicode(10))
    group: Mapped[str] = mapped_column("group_name", Label(100), default="", nullable=True)
    token_hash: Mapped[str] = mapped_column(Unicode(64), unique=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("projects.id"))  # pipeline: ekip
    active: Mapped[bool] = mapped_column(default=True, server_default=true())
    expires_at: Mapped[datetime | None]
    last_seen: Mapped[datetime | None]
    platforms: Mapped[str | None] = mapped_column(Unicode(50))  # son bildirdiği: "web,android"


class Run(Base):
    __tablename__ = "runs"
    project_id: Mapped[int] = mapped_column(default=1, server_default="1", index=True)
    id: Mapped[str] = mapped_column(Unicode(32), primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("test_versions.id"))
    environment_id: Mapped[int] = mapped_column(ForeignKey("environments.id"))
    status: Mapped[str] = mapped_column(Unicode(10), default="queued", index=True)
    requested_by: Mapped[str] = mapped_column(Unicode(64))
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)
    started_at: Mapped[datetime | None] = mapped_column(Timestamp)
    finished_at: Mapped[datetime | None]
    lease_until: Mapped[datetime | None]
    attempts: Mapped[int] = mapped_column(default=0)
    tries: Mapped[int] = mapped_column(default=1, server_default="1")  # otomatik tekrar dahil
    error: Mapped[str | None] = mapped_column(UnicodeText)
    data_row: Mapped[int | None]  # veriyle koşumda satır sırası (0'dan)
    data_label: Mapped[str | None] = mapped_column(Label(100), nullable=True)  # satır adı
    # Ortak tablodan koşumda satır kuyruğa girerken kopyalanır: tablo sonradan değişse de aynısı koşar.
    data_values: Mapped[dict | None] = mapped_column(LongJson, nullable=True)
    platform: Mapped[str] = mapped_column(Unicode(10), default="web", server_default="web")
    visible: Mapped[bool] = mapped_column(default=False, server_default=false())  # tarayıcı penceresi açılsın
    target: Mapped[str] = mapped_column(Label(100), default="", nullable=True)  # makine/grup; "" = herhangi
    browser: Mapped[str | None] = mapped_column(Label(10), nullable=True)  # chrome/msedge; boş: ayara göre
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id", name="fk_runs_agent"))
    batch_id: Mapped[str | None] = mapped_column(
        ForeignKey("batches.id", name="fk_runs_batch"), index=True)
    quarantined: Mapped[bool] = mapped_column(default=False, server_default=false())  # kuyruğa girerken
    # Test kullanıcısı havuzu; account koşum alınırken ayrılır
    account_pool: Mapped[str | None] = mapped_column(Label(40), nullable=True)
    account: Mapped[str | None] = mapped_column(Label(100), nullable=True)
    cause: Mapped[str | None] = mapped_column(Label(100), nullable=True)  # kullanıcının düzelttiği neden
    reviewed_by: Mapped[str | None] = mapped_column(Label(64), nullable=True)  # iyileştirmeyi onaylayan
    version: Mapped[TestVersion] = relationship()
    environment: Mapped[Environment] = relationship()
    steps: Mapped[list["RunStep"]] = relationship(order_by="RunStep.number",
                                                  cascade="all, delete-orphan")


class RunStep(Base):
    __tablename__ = "run_steps"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    description: Mapped[str] = mapped_column(UnicodeText)
    passed: Mapped[bool]
    error: Mapped[str | None] = mapped_column(UnicodeText)
    screenshot: Mapped[str | None] = mapped_column(UnicodeText)
    healed: Mapped[str | None] = mapped_column(UnicodeText)
    evidence: Mapped[str | None] = mapped_column(UnicodeText)
    target: Mapped[dict | None] = mapped_column(JsonText, nullable=True)
    page: Mapped[str | None] = mapped_column(UnicodeText)


class HealingProposal(Base):
    """Yapay zekânın yeni hedef önerisi; insan onaylamadan hiçbir şey değişmez."""
    __tablename__ = "healing_proposals"
    id: Mapped[int] = key_column()
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"))
    step_number: Mapped[int]
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id"))
    action: Mapped[str] = mapped_column(Unicode(32))
    old_target: Mapped[dict] = mapped_column(JsonText)
    new_target: Mapped[dict] = mapped_column(JsonText)
    confidence: Mapped[int]
    reason: Mapped[str] = mapped_column(Unicode(500))
    status: Mapped[str] = mapped_column(Unicode(10), default="pending")
    decided_by: Mapped[str | None] = mapped_column(Unicode(64))
    decided_at: Mapped[datetime | None] = mapped_column(Timestamp)
    created_at: Mapped[datetime] = mapped_column(Timestamp, default=now)


class AiDecision(Base):
    """Her yapay zekâ çağrısının izi: kim, hangi model ve prompt, sonuç. İçerik saklanmaz."""
    __tablename__ = "ai_decisions"
    id: Mapped[int] = key_column()
    at: Mapped[datetime] = mapped_column(Timestamp, default=now)
    actor: Mapped[str] = mapped_column(Unicode(64))
    kind: Mapped[str] = mapped_column(Unicode(16))
    model: Mapped[str] = mapped_column(Unicode(100))
    prompt_version: Mapped[str] = mapped_column(Unicode(32))
    outcome: Mapped[str] = mapped_column(Unicode(16))
    attempts: Mapped[int] = mapped_column(default=0)


class AuditEntry(Base):
    """Zincirli kayıt: her satır bir öncekinin özetini taşır."""
    __tablename__ = "audit_log"
    id: Mapped[int] = key_column()
    at: Mapped[datetime]
    actor: Mapped[str] = mapped_column(Unicode(64))
    action: Mapped[str] = mapped_column(Unicode(64))
    detail: Mapped[dict] = mapped_column(LongJson)
    previous_hash: Mapped[str] = mapped_column(Unicode(64), unique=True)
    hash: Mapped[str] = mapped_column(Unicode(64))


class AuditLock(Base):
    """Tek satır: denetim kaydı yazanlar sıraya girer."""
    __tablename__ = "audit_lock"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    writes: Mapped[int] = mapped_column(default=0)


class Block(Base):
    """Senaryolarda tekrar kullanılan adım grubu."""
    __tablename__ = "blocks"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_blocks_team_name"),)
    project_id: Mapped[int] = mapped_column(default=1, server_default="1", index=True)
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(100))
    steps: Mapped[list] = mapped_column(JsonText, default=list)
    updated_by: Mapped[str] = mapped_column(Unicode(64), default="")  # çift onay: kendi bloğunu onaylayamaz


class DataTable(Base):
    """Birden çok testin kullandığı veri tablosu (her satır bir koşum)."""
    __tablename__ = "data_tables"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_data_tables_team_name"),)
    project_id: Mapped[int] = mapped_column(default=1, server_default="1", index=True)
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(100))
    rows: Mapped[list] = mapped_column(LongJson, default=list)
    updated_by: Mapped[str] = mapped_column(Unicode(64), default="")  # çift onay: kendi verisini onaylayamaz


class Locator(Base):
    """Başarılı koşumda öğrenilen yedek seçiciler (adım başına)."""
    __tablename__ = "locators"
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id"), primary_key=True,
                                         autoincrement=False)
    step_key: Mapped[str] = mapped_column(Unicode(64), primary_key=True)
    saved: Mapped[dict] = mapped_column(JsonText, default=dict)


class AppSetting(Base):
    """Yöneticinin arayüzden açıp kapattığı gizli olmayan seçenekler (satır yoksa varsayılan)."""
    __tablename__ = "app_settings"
    name: Mapped[str] = mapped_column(Unicode(32), primary_key=True)
    value: Mapped[str] = mapped_column(Unicode(200))


class LlmSettings(Base):
    __tablename__ = "llm_settings"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    provider: Mapped[str] = mapped_column(Unicode(32))
    model: Mapped[str] = mapped_column(Unicode(100))
    base_url: Mapped[str] = mapped_column(Unicode(200))
    api_key: Mapped[str | None] = mapped_column(UnicodeText)  # şifreli
    vision: Mapped[bool | None]  # boş = kapalı: görüntü parçası sağlayıcıya gönderilmez
    full_page: Mapped[bool | None]  # boş = kapalı: adımlardan sonraki sayfanın yalnız öğe adları gönderilir


class Integration(Base):
    """Uygulamadan bağlanan dış sistem (jira, teams, smtp, ldap)."""
    __tablename__ = "integrations"
    name: Mapped[str] = mapped_column(Unicode(16), primary_key=True)
    url: Mapped[str] = mapped_column(Unicode(300))  # teams için yalnız sunucu adı
    project: Mapped[str] = mapped_column(Unicode(32), default="")
    secret: Mapped[str | None] = mapped_column(UnicodeText)  # şifreli
    options: Mapped[dict | None] = mapped_column(JsonText, nullable=True)  # gizli olmayan ek alanlar


class DbAccount(Base):
    """Testlerin sorgu çalıştırdığı veritabanı kullanıcısı; parola bir kez girilir, birçok bağlantı kullanır."""
    __tablename__ = "db_accounts"
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(60), unique=True)
    username: Mapped[str] = mapped_column(Unicode(100))
    secret: Mapped[str] = mapped_column(UnicodeText)  # şifreli


class DbConnection(Base):
    __tablename__ = "db_connections"
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(60), unique=True)
    kind: Mapped[str] = mapped_column(Unicode(16))  # mssql | postgresql
    host: Mapped[str] = mapped_column(Unicode(200))
    port: Mapped[int | None] = mapped_column(nullable=True)
    database: Mapped[str] = mapped_column(Unicode(128))
    account_id: Mapped[int | None] = mapped_column(ForeignKey("db_accounts.id"), nullable=True)  # boş: Windows kimliği
    verify: Mapped[bool] = mapped_column(default=True, server_default=true())  # sunucu sertifikası doğrulansın
    teams: Mapped[list | None] = mapped_column(LongJson, nullable=True)  # ekip kimlikleri; boş: tüm ekipler


class AllowedHost(Base):
    """Arayüzden izin verilen sunucu (dosyadaki listeye ek)."""
    __tablename__ = "allowed_hosts"
    __table_args__ = (UniqueConstraint("host", "kind", name="uq_allowed_hosts"),)
    id: Mapped[int] = key_column()
    host: Mapped[str] = mapped_column(Unicode(260))
    kind: Mapped[str] = mapped_column(Unicode(16))  # test | integration
    note: Mapped[str | None] = mapped_column(Label(200), nullable=True)
    added_by: Mapped[str] = mapped_column(Unicode(64))
    created_at: Mapped[datetime] = mapped_column(default=now)


class Suite(Base):
    __tablename__ = "suites"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_suites_team_name"),)
    project_id: Mapped[int] = mapped_column(default=1, server_default="1", index=True)
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(100))
    screen: Mapped[str] = mapped_column(Label(100), default="", nullable=True)
    product_id: Mapped[int | None]  # ekran kuralının projesi; boş: tüm projeler
    tag: Mapped[str] = mapped_column(Label(50), default="", nullable=True)
    test_ids: Mapped[list] = mapped_column(LongJson, default=list)


class Plan(Base):
    __tablename__ = "plans"
    __table_args__ = (UniqueConstraint("project_id", "name", name="uq_plans_team_name"),)
    project_id: Mapped[int] = mapped_column(default=1, server_default="1", index=True)
    id: Mapped[int] = key_column()
    name: Mapped[str] = mapped_column(Unicode(100))
    environment_id: Mapped[int] = mapped_column(ForeignKey("environments.id"))
    suite_ids: Mapped[list] = mapped_column(JsonText, default=list)
    # Zamanlama: sunucu saatiyle "SS:DD" ve günler (0=Pazartesi)
    run_time: Mapped[str] = mapped_column(Label(5), nullable=True)
    run_days: Mapped[list] = mapped_column(ShortJson, default=list, server_default="[]")
    target: Mapped[str] = mapped_column(Label(100), default="", nullable=True)  # makine/grup
    last_scheduled: Mapped[str] = mapped_column(Label(10), nullable=True)
    priorities: Mapped[str] = mapped_column(Label(10), default="", nullable=True)  # "": hepsi, "P1", "P1,P2"
    browser: Mapped[str] = mapped_column(Label(10), default="", nullable=True)  # "": ortama göre


class Batch(Base):
    """Bir set veya planın toplu koşumu."""
    __tablename__ = "batches"
    skipped: Mapped[list | None] = mapped_column(LongJson, nullable=True)  # koşulmayan testler
    notified_at: Mapped[datetime | None] = mapped_column(Timestamp)
    plan_id: Mapped[int | None] = mapped_column(index=True)  # plan silinse de geçmiş kalır
    project_id: Mapped[int] = mapped_column(default=1, server_default="1", index=True)
    id: Mapped[str] = mapped_column(Unicode(32), primary_key=True)
    title: Mapped[str] = mapped_column(Unicode(200))
    environment_id: Mapped[int] = mapped_column(ForeignKey("environments.id"))
    requested_by: Mapped[str] = mapped_column(Unicode(64))
    created_at: Mapped[datetime] = mapped_column(default=now, index=True)


class Membership(Base):
    """Kullanıcının üye olduğu ekipler (ekip = projects tablosu)."""
    __tablename__ = "memberships"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True,
                                         autoincrement=False)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), primary_key=True,
                                            autoincrement=False)


# Ekibe ait kayıtlar. Yeni bir tür eklenirse buraya yazılmalı.
SCOPED = (Test, Block, DataTable, Suite, Plan, Batch, Run, HealingProposal, Product)


@event.listens_for(Session, "do_orm_execute")
def only_visible_teams(state):
    teams = scope.visible.get()
    if teams is None or not state.is_select or state.execution_options.get("all_teams"):
        return
    state.statement = state.statement.options(*(
        with_loader_criteria(model, model.project_id.in_(teams), include_aliases=True)
        for model in SCOPED))


def among(column, values):
    """IN süzgeci; binlerce değerde de çalışır. Değerler sorguya yazılır (SQL Server en çok 2100
    parametre alır) ve 900'lük dilimlere bölünür (Oracle bir listede en çok 1000 alır)."""
    values = list(values)
    return or_(false(), *(column.in_(bindparam(None, values[i:i + 900], expanding=True, literal_execute=True))
                          for i in range(0, len(values), 900)))


def connect(url: str | URL) -> sessionmaker:
    url = make_url(url)
    if url.get_backend_name() == "mssql":  # sürücü, bağlantıda açık sonuç varken ikinci sorguya izin versin
        url = url.update_query_dict({"MARS_Connection": "yes"})
    if url.get_backend_name() != "sqlite":
        return sessionmaker(create_engine(url, pool_pre_ping=True, isolation_level="READ COMMITTED"))
    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.isolation_level = None
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=15000")

    @event.listens_for(engine, "begin")
    def begin(connection):  # yazarlar sıraya girer
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    return sessionmaker(engine)


def migrate(url: str | URL) -> None:
    config = AlembicConfig()
    config.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    text = make_url(url).render_as_string(hide_password=False)
    config.set_main_option("sqlalchemy.url", text.replace("%", "%%"))
    command.upgrade(config, "head")
