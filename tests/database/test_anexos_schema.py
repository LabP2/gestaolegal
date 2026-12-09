"""Constraints dos cinco donos, com FKs SQLite efetivamente ligadas."""
import pytest
from sqlalchemy import exc
from tests.database.test_fk_composta import conn, _inserir, _unidade


def test_pasta_de_outro_dono_e_recusada(conn):
    unidade = _unidade(conn, 1)
    orientacao = _inserir(conn, "orientacao_juridica", tenant_id=1, unidade_id=unidade)
    atendido = _inserir(conn, "atendidos", tenant_id=1, unidade_id=unidade)
    pasta = _inserir(conn, "pastas_anexos", tenant_id=1, id_orientacao=orientacao, nome="Documentos")
    _inserir(conn, "anexos", tenant_id=1, id_orientacao=orientacao, id_pasta=pasta)
    with pytest.raises(exc.IntegrityError, match="FOREIGN KEY"):
        _inserir(conn, "anexos", tenant_id=1, id_atendido=atendido, id_pasta=pasta)
    with pytest.raises(exc.IntegrityError, match="FOREIGN KEY"):
        _inserir(conn, "pastas_anexos", tenant_id=1, id_atendido=atendido, id_pasta_pai=pasta, nome="Filha")


def test_exatamente_um_dono_e_unicidade_na_raiz(conn):
    unidade = _unidade(conn, 1)
    atendido = _inserir(conn, "atendidos", tenant_id=1, unidade_id=unidade)
    for tabela in ("anexos", "pastas_anexos"):
        with pytest.raises(exc.IntegrityError, match="CHECK"):
            _inserir(conn, tabela, tenant_id=1)
    _inserir(conn, "pastas_anexos", tenant_id=1, id_atendido=atendido, nome="Documentos")
    with pytest.raises(exc.IntegrityError, match="UNIQUE"):
        _inserir(conn, "pastas_anexos", tenant_id=1, id_atendido=atendido, nome="Documentos")
