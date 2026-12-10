"""Preenche tamanhos ausentes, sem mover bytes. Executar no contêiner da API.

Idempotente: só atualiza tamanho IS NULL; indisponíveis continuam marcados.
"""
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, update
from gestaolegal.database.tables import anexos
from gestaolegal.services import private_file_storage
from gestaolegal.utils.request_context import contexto_tenant, sem_tenant

CATEGORIAS = {"id_caso": "casos", "id_orientacao": "orientacoes",
              "id_processo": "processos", "id_evento": "eventos", "id_atendido": "atendidos"}


def preencher(engine) -> int:
    import os
    with sem_tenant("reconciliação de tamanhos de anexos"), engine.connect() as conn:
        rows = conn.execute(select(anexos).where(anexos.c.tamanho.is_(None))).mappings().all()
    total = 0
    for row in rows:
        if row["indisponivel_origem"] or not row["link_arquivo"]:
            continue
        categoria = next(c for coluna, c in CATEGORIAS.items() if row[coluna] is not None)
        with contexto_tenant(row["tenant_id"]):
            caminho = private_file_storage.resolve(categoria, row["link_arquivo"])
            if not os.path.isfile(caminho):
                continue
            tamanho = os.path.getsize(caminho)
            with engine.begin() as conn:
                result = conn.execute(update(anexos).where(
                    anexos.c.id == row["id"], anexos.c.tenant_id == row["tenant_id"],
                    anexos.c.tamanho.is_(None),
                ).values(tamanho=tamanho))
                total += result.rowcount
    return total


if __name__ == "__main__":
    from gestaolegal import create_app
    from gestaolegal.database.session import engine
    app = create_app()
    with app.app_context():
        print(f"Tamanhos preenchidos: {preencher(engine)}")
