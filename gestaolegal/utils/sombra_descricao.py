"""Coluna sombra `descricao_busca`: a descrição em texto puro, usada na busca.

Ponto único de gravação: um listener `before_execute` no engine da API
recalcula a sombra com `descricao_em_texto` em todo INSERT e UPDATE de
`casos` e `orientacao_juridica` que grave `descricao`, venha de repositório,
script ou teste. Um `descricao_busca` enviado junto é substituído; descrição
vazia grava NULL, nunca ''.

Fica de fora o que não passa por este engine nem por SQLAlchemy Core:
`text()`, o seed (`scripts/seed_database.py`, que preenche a coluna por
conta própria) e cargas SQL externas. **Carga SQL externa que grave
`descricao` precisa gravar também `descricao_busca` =
`descricao_em_texto(descricao)` (NULL se vazia)**; a migration b2d4f6a8c0e1
faz isso em lote. Se não gravar, a busca ainda encontra a linha, por um
caminho mais lento (`BaseRepository.ids_sem_sombra_com`).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.sql.dml import Insert, Update
from sqlalchemy.sql.elements import BindParameter, ClauseElement
from sqlalchemy.util import immutabledict

from gestaolegal.utils.texto_rico import descricao_em_texto

TABELAS = frozenset({"casos", "orientacao_juridica"})


def sombra(descricao: str | None) -> str | None:
    return (descricao_em_texto(descricao) if descricao else "") or None


def _literal(valor: Any) -> Any:
    if isinstance(valor, BindParameter) and valor.callable is None and not valor.required:
        return valor.value
    if isinstance(valor, ClauseElement):
        raise ValueError(
            "descricao gravada como expressão SQL: descricao_busca não tem como ser calculada"
        )
    return valor


def _linha_com_sombra(linha: Mapping) -> Mapping:
    valores = {getattr(k, "key", k): v for k, v in linha.items()}
    if "descricao" not in valores:
        return linha
    nova = {k: v for k, v in linha.items() if getattr(k, "key", k) != "descricao_busca"}
    nova["descricao_busca"] = sombra(_literal(valores["descricao"]))
    return nova


def _antes(conn, stmt, multiparams, params, execution_options):
    if not isinstance(stmt, (Insert, Update)) or getattr(stmt.table, "name", None) not in TABELAS:
        return stmt, multiparams, params
    if stmt._multi_values or getattr(stmt, "_ordered_values", None):
        raise ValueError("insert().values([...]) e ordered_values sem suporte em casos/orientacao_juridica")
    if stmt._values:
        ajustada = _linha_com_sombra(stmt._values)
        if ajustada is not stmt._values:
            # Cópia com os valores trocados: `.values()` não remove um
            # `descricao_busca` já posto (nem chaveado pela Column).
            busca = ajustada.pop("descricao_busca")
            stmt = stmt._clone()
            stmt._values = immutabledict(ajustada)
            stmt = stmt.values(descricao_busca=busca)
    if multiparams:
        multiparams = [_linha_com_sombra(linha) for linha in multiparams]
    if params:
        params = _linha_com_sombra(params)
    return stmt, multiparams, params


def instalar_sombra(engine: Engine) -> None:
    """Liga o recálculo da sombra num engine. Idempotente."""
    if not event.contains(engine, "before_execute", _antes):
        event.listen(engine, "before_execute", _antes, retval=True)
