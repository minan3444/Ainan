"""Uygulama veritabanının bağlantı adresi: .env / ortam değişkenlerinden."""
from collections.abc import Mapping
from importlib.util import find_spec
from pathlib import Path

from sqlalchemy.engine import URL, make_url

from app.adapters.ops.logs import register_secret

# tür: (SQLAlchemy sürücü adı, varsayılan port, gereken Python paketi)
SERVERS = {
    "postgresql": ("postgresql+psycopg", 5432, "psycopg"),
    "mssql": ("mssql+pyodbc", 1433, "pyodbc"),
    "mysql": ("mysql+pymysql", 3306, "pymysql"),
    "oracle": ("oracle+oracledb", 1521, "oracledb"),
}
LOCAL = ("localhost", "127.0.0.1")


def database_url(env: Mapping[str, str], root: Path) -> URL:
    """DATABASE_URL verilmişse o, yoksa DB_* alanları. Varsayılan: data/tap.db (SQLite)."""
    if env.get("DATABASE_URL"):
        url = make_url(env["DATABASE_URL"])
        register_secret(str(url.password or ""))
        return url
    kind = (env.get("DB_TYPE") or "sqlite").lower()
    if kind == "sqlite":
        path = root / (env.get("DB_NAME") or "data/tap.db")
        path.parent.mkdir(parents=True, exist_ok=True)
        return URL.create("sqlite", database=path.as_posix())
    if kind not in SERVERS:
        raise ValueError(f"DB_TYPE şunlardan biri olmalı: sqlite, {', '.join(SERVERS)}")
    driver, port, package = SERVERS[kind]
    windows_auth = kind == "mssql" and not env.get("DB_USER")
    needed = ["DB_HOST", "DB_NAME"] + ([] if windows_auth else ["DB_USER", "DB_PASSWORD"])
    if missing := [key for key in needed if not env.get(key)]:
        raise ValueError(f"{kind} için .env içinde eksik alan: {', '.join(missing)}")
    if not find_spec(package):
        raise ValueError(f"{kind} sürücüsü kurulu değil: pip install {package}")
    host, database, ca = env["DB_HOST"], env["DB_NAME"], env.get("DB_SSL_CA")
    # Uzak sunucuda varsayılan: şifreli bağlantı + sertifika doğrulama.
    verify = (env.get("DB_SSL") or ("off" if host in LOCAL else "verify")).lower() != "off"
    query: dict[str, str] = {}
    if kind == "postgresql" and verify:
        query = {"sslmode": "verify-full", **({"sslrootcert": ca} if ca else {})}
    elif kind == "mssql":
        query = {"driver": env.get("DB_ODBC_DRIVER") or "ODBC Driver 17 for SQL Server",
                 "Encrypt": "yes", "TrustServerCertificate": "no" if verify else "yes"}
        if windows_auth:
            query["Trusted_Connection"] = "yes"
    elif kind == "mysql":
        query = {"charset": "utf8mb4"}
        if verify:
            query |= {"ssl_verify_cert": "true", "ssl_verify_identity": "true",
                      **({"ssl_ca": ca} if ca else {})}
    elif kind == "oracle":
        query = {"service_name": database}
        database = None
    password = env.get("DB_PASSWORD") or None
    register_secret(password or "")
    return URL.create(driver, username=env.get("DB_USER") or None, password=password, host=host,
                      port=int(env.get("DB_PORT") or port), database=database, query=query)
