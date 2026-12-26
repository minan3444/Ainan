from alembic import context
from sqlalchemy import create_engine

from app.adapters.persistence.db import Base

url = context.config.get_main_option("sqlalchemy.url")
if context.is_offline_mode():  # SQL betiği üretimi (veritabanı yöneticisi elle uygulayabilir)
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata,
                          render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
