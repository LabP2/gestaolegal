"""Worker da sugestão de relevância do DJEN. Não consulta a API do DJEN.

docs/plano-djen-sugestao-relevancia.md, seção 6. A cada ciclo, por NPJ:
expira execuções presas (15 min), pontua lotes de publicações novas de cada
unidade com modelo ativo (subprocesso de até 60 s), avalia o gatilho do
treino automático e, por fim, executa no máximo um treino da fila
(subprocesso de até 10 min). Um treino longo atrasa as sugestões das outras
unidades em minutos. Pedidos sobrevivem a reinícios.
"""

import argparse
import logging
import subprocess
import sys
import time

logger = logging.getLogger(__name__)


def executar_item(app, tenant, unidade, treino=None, token=None):
    from gestaolegal.services.djen_sugestao_service import DjenSugestaoService
    from gestaolegal.utils.request_context import contexto_tenant

    with app.test_request_context(), contexto_tenant(tenant):
        servico = DjenSugestaoService()
        if treino:
            return servico.executar_treino(treino, token)
        return servico.processar_previsoes(unidade)


def _comando(tenant, unidade, treino=None, token=None):
    comando = [sys.executable, "-m", "scripts.processar_djen_modelos", "--tenant", str(tenant), "--unidade", str(unidade)]
    if treino:
        comando += ["--treino", str(treino), "--token", token]
    return comando


def ciclo(app, executar=subprocess.run):
    from gestaolegal.repositories.tenant_repository import TenantRepository
    from gestaolegal.services.djen_sugestao_service import DjenSugestaoService
    from gestaolegal.utils.request_context import contexto_tenant, sem_tenant

    with app.test_request_context(), sem_tenant("worker de modelos: NPJs habilitados"):
        tenants = [x.id for x in TenantRepository().listar_para_djen() if x.ativo and x.djen_ativo]
    fila = None
    for tenant in tenants:
        with app.test_request_context(), contexto_tenant(tenant):
            servico = DjenSugestaoService()
            servico.expirar()
            unidades = servico.unidades_do_tenant()
            pontuar = [u for u in unidades if (m := servico.modelo_ativo(u)) and servico.candidatas(u, m["id"], limite=1)]
        for unidade in pontuar:
            try:
                executar(_comando(tenant, unidade), check=True, timeout=60)
            except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
                logger.exception("Worker de modelos: falha ao pontuar a unidade %s do NPJ %s", unidade, tenant)
        with app.test_request_context(), contexto_tenant(tenant):
            servico = DjenSugestaoService()
            for unidade in unidades:
                servico.avaliar_gatilho(unidade)
            if fila is None and (proximo := servico.proximo_na_fila()):
                fila = (tenant, dict(proximo))
    if fila is None:
        return
    tenant, item = fila
    try:
        executar(_comando(tenant, item["unidade_id"], item["id"], item["token"]), check=True, timeout=600)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError):
        logger.exception("Worker de modelos: treino %s interrompido", item["id"])
        with app.test_request_context(), contexto_tenant(tenant):
            DjenSugestaoService().finalizar(
                item["id"], item["token"], "erro",
                "Treino interrompido ou acima de 10 minutos. Solicite novamente.", erro="Treino interrompido",
            )


def main():
    from gestaolegal import create_app

    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant", type=int)
    parser.add_argument("--unidade", type=int)
    parser.add_argument("--treino", type=int)
    parser.add_argument("--token")
    args = parser.parse_args()
    app = create_app()
    if args.tenant is not None:
        if args.unidade is None or bool(args.treino) != bool(args.token):
            parser.error("--unidade é obrigatório; --treino exige --token")
        executar_item(app, args.tenant, args.unidade, args.treino, args.token)
        return
    while True:
        try:
            ciclo(app)
        except Exception:
            logger.exception("Ciclo de modelos falhou; nova tentativa em 15 segundos")
        time.sleep(15)


if __name__ == "__main__":
    main()
