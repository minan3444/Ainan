"""Testlerin veritabanı kullanıcıları ve bağlantıları (yönetici tanımlar, parola şifreli ve geri okunmaz)."""
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.access import audit
from app.adapters.access.vault import Vault
from app.adapters.connectors import sqlsource
from app.adapters.ops.logs import register_secret
from app.adapters.persistence.db import DbAccount, DbConnection, Project


def _required(value: str, label: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError(f"{label} gerekli")
    return value


def _unique(db: Session, model, name: str, item) -> None:
    other = db.scalar(select(model).where(model.name == name))
    if other and other is not item:
        raise ValueError(f"bu ad kullanılıyor: {name}")


def _get(db: Session, model, item_id: int):
    if not (item := db.get(model, item_id)):
        raise LookupError("kayıt bulunamadı")
    return item


def overview(db: Session) -> dict:
    accounts = db.scalars(select(DbAccount).order_by(DbAccount.name)).all()
    connections = db.scalars(select(DbConnection).order_by(DbConnection.name)).all()
    return {"accounts": [{"id": a.id, "name": a.name, "username": a.username} for a in accounts],
            "connections": [{"id": c.id, "name": c.name, "kind": c.kind, "host": c.host, "port": c.port,
                             "database": c.database, "account_id": c.account_id, "verify": c.verify,
                             "teams": c.teams} for c in connections]}


def save_account(db: Session, vault: Vault, actor: str, account_id: int | None,
                 name: str, username: str, password: str) -> int:
    account = _get(db, DbAccount, account_id) if account_id else DbAccount()
    name = _required(name, "Ad")
    _unique(db, DbAccount, name, account)
    account.name, account.username = name, _required(username, "Kullanıcı adı")
    if password:
        account.secret = vault.encrypt(password)
    elif not account_id:
        raise ValueError("Parola gerekli")
    db.add(account)
    db.flush()
    audit.record(db, actor, "db_account.save", account=name)
    return account.id


def delete_account(db: Session, actor: str, account_id: int) -> None:
    account = _get(db, DbAccount, account_id)
    if db.scalar(select(DbConnection.id).where(DbConnection.account_id == account_id).limit(1)):
        raise ValueError("bu kullanıcıyı kullanan bağlantı var; önce bağlantıyı değiştirin")
    db.delete(account)
    audit.record(db, actor, "db_account.delete", account=account.name)


def save_connection(db: Session, actor: str, connection_id: int | None, name: str, kind: str, host: str,
                    port: int | None, database: str, account_id: int | None, verify: bool,
                    teams: list[int] | None) -> int:
    item = _get(db, DbConnection, connection_id) if connection_id else DbConnection()
    name, host = _required(name, "Ad"), _required(host, "Sunucu")
    database = _required(database, "Veritabanı")
    _unique(db, DbConnection, name, item)
    if kind not in sqlsource.KINDS:
        raise ValueError("bilinmeyen veritabanı türü")
    if any(c in host + database for c in ";{}="):  # bağlantı metnine ek ayar sokulamasın
        raise ValueError("sunucu ve veritabanı adında ; { } = kullanılamaz")
    if account_id:
        _get(db, DbAccount, account_id)
    elif kind != "mssql":
        raise ValueError("Veritabanı kullanıcısı seçin")
    if teams is not None:
        if not teams:
            raise ValueError("en az bir ekip seçin veya \"Tüm ekipler\"i işaretleyin")
        known = set(db.scalars(select(Project.id)))
        if not set(teams) <= known:
            raise ValueError("bilinmeyen ekip")
    item.name, item.kind, item.host, item.port, item.database = name, kind, host, port, database
    item.account_id, item.verify, item.teams = account_id, verify, teams
    db.add(item)
    db.flush()
    audit.record(db, actor, "db_connection.save", connection=name, host=host, database=database,
                 account=account_id, teams=teams, verify=verify)
    return item.id


def delete_connection(db: Session, actor: str, connection_id: int) -> None:
    item = _get(db, DbConnection, connection_id)
    db.delete(item)
    audit.record(db, actor, "db_connection.delete", connection=item.name)


def names_for(db: Session, teams: tuple[int, ...] | None) -> list[str]:
    """Verilen ekiplerin kullanabileceği bağlantı adları (None: sınırsız)."""
    return [c.name for c in db.scalars(select(DbConnection).order_by(DbConnection.name))
            if teams is None or c.teams is None or set(teams) & set(c.teams)]


def _engine(db: Session, vault: Vault, item: DbConnection):
    username = password = ""
    if item.account_id:
        account = _get(db, DbAccount, item.account_id)
        username, password = account.username, vault.decrypt(account.secret)
        register_secret(password)
    return sqlsource.engine_for(item.kind, item.host, item.port, item.database, username, password, item.verify)


def check(db: sessionmaker, vault: Vault, connection_id: int) -> None:
    with db.begin() as session:
        engine = _engine(session, vault, _get(session, DbConnection, connection_id))
    sqlsource.fetch_value(engine, "SELECT 1")


def query(db: sessionmaker, vault: Vault, team: int, name: str, sql: str) -> str:
    """Koşum sırasında: bağlantı bu ekibe açıksa sorguyu çalıştırır ve tek değeri döner."""
    with db.begin() as session:
        item = session.scalar(select(DbConnection).where(DbConnection.name == name))
        if not item or (item.teams is not None and team not in item.teams):
            raise ValueError(f"'{name}' bağlantısı yok veya bu ekibe açık değil")
        engine = _engine(session, vault, item)
    return sqlsource.fetch_value(engine, sql)
