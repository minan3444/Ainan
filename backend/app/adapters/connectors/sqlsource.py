"""Testlerin veritabanı sorguları: tek sorgu, tek değer, her zaman geri alınır (rollback).

Sorgu sonucu hiçbir yere yazılmaz. Asıl koruma, tanımlanan veritabanı kullanıcısının yalnız okuma yetkisidir.
"""
import re
from datetime import date
from decimal import Decimal
from importlib.util import find_spec

from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from app.adapters.persistence.database import LOCAL, SERVERS
from app.domain.data_checks import check_read_only

KINDS = ("mssql", "postgresql")
TIMEOUT_SECONDS = 30
LOGIN_SECONDS = 10


def _odbc_driver() -> str:
    import pyodbc

    installed = pyodbc.drivers()
    for version in ("18", "17"):
        if (name := f"ODBC Driver {version} for SQL Server") in installed:
            return name
    raise ValueError("SQL Server ODBC sürücüsü kurulu değil (ODBC Driver 17 veya 18)")


def engine_for(kind: str, host: str, port: int | None, database: str, username: str, password: str, verify: bool):
    if kind not in KINDS:
        raise ValueError(f"veritabanı türü şunlardan biri olmalı: {', '.join(KINDS)}")
    driver, _, package = SERVERS[kind]
    if not find_spec(package):
        raise ValueError(f"{kind} sürücüsü kurulu değil: pip install {package}")
    local = host.split("\\")[0].lower() in (*LOCAL, ".", "(local)")
    verify = verify and not local
    if kind == "mssql":
        query = {"driver": _odbc_driver(), "Encrypt": "yes", "TrustServerCertificate": "no" if verify else "yes"}
        if not username:
            query["Trusted_Connection"] = "yes"
        arguments = {"timeout": LOGIN_SECONDS}
    else:
        query = {"sslmode": "verify-full"} if verify else {}
        arguments = {"connect_timeout": LOGIN_SECONDS, "options":
                     f"-c default_transaction_read_only=on -c statement_timeout={TIMEOUT_SECONDS * 1000}"}
    url = URL.create(driver, username=username or None, password=password or None, host=host, port=port,
                     database=database, query=query)
    return create_engine(url, poolclass=NullPool, connect_args=arguments)


def _text(value) -> str:
    if value is None:
        raise ValueError("sorgudaki değer boş (NULL)")
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (float, Decimal)):
        text = format(Decimal(repr(value)) if isinstance(value, float) else value, "f")
        if "." in text:
            text = text.rstrip("0").rstrip(".")
            if len(text.partition(".")[2]) == 3:
                text += "0"  # "1.125" bin sayılmasın
        return text
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        raise ValueError("ikili (binary) sütun kullanılamaz")
    return str(value)


def _reason(exc: SQLAlchemyError) -> str:
    """Sunucunun iletisi veri içerebilir: ilk tırnaktan sonrası atılır."""
    original = getattr(exc, "orig", None) or exc
    message = str(original.args[-1] if original.args else original)  # pyodbc: (kod, ileti)
    message = re.sub(r"\[(Microsoft|ODBC Driver[^\]]*|SQL Server)\]|\(SQL\w+\)", "", message)
    message, *quoted = re.split(r"['\"]", message.strip(), maxsplit=1)
    return (message.strip().splitlines()[0] if message.strip() else "")[:300] + (" …" if quoted else "")


def fetch_value(engine, sql: str) -> str:
    """Sorguyu çalıştırır; tam olarak bir satır ve bir sütun bekler."""
    check_read_only(sql)
    try:
        with engine.connect() as connection:  # commit yok: çıkışta geri alınır
            if engine.dialect.name == "mssql":
                connection.connection.dbapi_connection.timeout = TIMEOUT_SECONDS
            result = connection.execution_options(no_parameters=True).exec_driver_sql(sql)
            columns = len(result.keys())
            rows = result.fetchmany(2)
    except SQLAlchemyError as exc:
        raise ValueError("sorgu çalışmadı: " + _reason(exc)) from None
    finally:
        engine.dispose()
    if columns != 1:
        raise ValueError(f"sorgu tek sütun döndürmeli ({columns} sütun döndü)")
    if len(rows) != 1:
        raise ValueError("sorgu kayıt bulamadı" if not rows else "sorgu tek satır döndürmeli")
    return _text(rows[0][0])
