"""Recalcula `descricao_busca` de todos os casos e orientações. Executar no contêiner da API.

Reparo depois de gravação por SQL fora dos repositórios (carga, script, dump):
`descricao_busca` = `descricao_em_texto(descricao)`, NULL se vazia. Percorre
todas as linhas, não só as NULL, em lotes por id, e só grava a que diverge;
rodar de novo não altera nada.

    uv run python scripts/recalcular_descricao_busca.py
"""
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, update

from gestaolegal.database.tables import casos, orientacao_juridica
from gestaolegal.utils.request_context import sem_tenant
from gestaolegal.utils.texto_rico import descricao_busca

LOTE = 500


def recalcular(engine, lote: int = LOTE) -> dict[str, int]:
    """Linhas corrigidas por tabela."""
    corrigidas = {}
    with sem_tenant("manutenção: recalcular descricao_busca"):
        for tabela in (casos, orientacao_juridica):
            corrigidas[tabela.name] = ultimo = 0
            while True:
                with engine.begin() as conn:
                    linhas = conn.execute(
                        select(tabela.c.id, tabela.c.descricao, tabela.c.descricao_busca)
                        .where(tabela.c.id > ultimo).order_by(tabela.c.id).limit(lote)
                    ).all()
                    for linha in linhas:
                        certa = descricao_busca(linha.descricao)
                        if linha.descricao_busca != certa:
                            conn.execute(
                                update(tabela).where(tabela.c.id == linha.id)
                                .values(descricao_busca=certa)
                            )
                            corrigidas[tabela.name] += 1
                if not linhas:
                    break
                ultimo = linhas[-1].id
    return corrigidas


if __name__ == "__main__":
    from gestaolegal.database.session import engine

    for nome, total in recalcular(engine).items():
        print(f"{nome}: {total} linha(s) corrigida(s)")
