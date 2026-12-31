from datetime import datetime, timezone

from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import DateTime, MetaData
from sqlalchemy.types import TypeDecorator

db = SQLAlchemy(metadata=MetaData(naming_convention={
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}))
migrate = Migrate()
csrf = CSRFProtect()


def agora() -> datetime:
    return datetime.now(timezone.utc)


class DataHora(TypeDecorator):
    """Sempre UTC com fuso, inclusive no SQLite, que não guarda o fuso."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, valor, dialect):
        return valor.astimezone(timezone.utc) if valor else None

    def process_result_value(self, valor, dialect):
        if valor and valor.tzinfo is None:
            return valor.replace(tzinfo=timezone.utc)
        return valor
