from contextlib import contextmanager
from typing import Generator

from flask import g, has_request_context
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from gestaolegal.config import Config
from gestaolegal.database.guarda_tenant import instalar_guarda
from gestaolegal.utils.sombra_descricao import instalar_sombra

engine = create_engine(
    Config.SQLALCHEMY_DATABASE_URI, **Config.SQLALCHEMY_ENGINE_OPTIONS, echo=False
)
# Recusa statements que escapem do tenant ativo (docs/plano-multitenant.md §2.3).
instalar_guarda(engine)
# Recalcula descricao_busca a cada gravação da descrição (utils/sombra_descricao.py).
instalar_sombra(engine)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_session() -> Session:
    if not has_request_context():
        return SessionLocal()

    if "db_session" not in g:
        g.db_session = SessionLocal()

    return g.db_session


def close_session(error=None) -> None:
    session = g.pop("db_session", None)

    if session is not None:
        try:
            if error:
                session.rollback()
            else:
                session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()


@contextmanager
def transaction() -> Generator[Session, None, None]:
    session = get_session()

    if not has_request_context():
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
    else:
        yield session
