"""Monitoramento por unidade, consultas compartilhadas e logs com retenção."""

from collections import defaultdict
from datetime import timedelta

from gestaolegal.config import Config
from gestaolegal.integrations.djen_client import TETO_RESULTADOS
from gestaolegal.repositories.djen_monitoramento_repository import (
    DjenMonitoramentoRepository,
)
from gestaolegal.exceptions import (
    ValidationException,
    NotFoundException,
    BusinessLogicException,
    ConflictException,
)
from gestaolegal.utils.cnj import normalizar_cnj
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.utils.tempo import agora_utc, hoje_brasilia, utc_para_brasilia

# Siglas aceitas pelo DJEN: a mesma lista de web/src/lib/utils/tribunais-djen.ts.
TRIBUNAIS_DJEN = frozenset(
    "TRF1 TRF2 TRF3 TRF4 TRF5 TRF6 TJMG TRE-MG TJMMG STJ TST TSE STM CJF CNJ SEEU PJECOR "
    "TJAC TJAL TJAM TJAP TJBA TJCE TJDFT TJES TJGO TJMA TJMS TJMT TJPA TJPB TJPE TJPI "
    "TJPR TJRJ TJRN TJRO TJRR TJRS TJSC TJSE TJSP TJTO TJMRS TJMSP".split()
    + [f"TRT{i}" for i in range(1, 25)]
    + [
        f"TRE-{uf}"
        for uf in "AC AL AM AP BA CE DF ES GO MA MS MT PA PE PI PR RJ RN RO RS SC SE SP TO".split()
    ]
)

MENSAGEM_TETO = (
    f"O DJEN devolve no máximo {TETO_RESULTADOS // 1000} mil resultados por consulta e "
    "esse teto foi atingido: parte das publicações pode ter ficado de fora. Reduza o período."
)


def grafia_parte(valor: str) -> str:
    """O `valor` do monitor por nome: espaços colapsados, maiúsculas, de 3 a
    150 caracteres depois das maiúsculas (que podem expandir: "ß" vira "SS")."""
    valor = " ".join(valor.split()).upper()
    if not 3 <= len(valor) <= 150:
        raise ValidationException("O nome deve ter entre 3 e 150 caracteres")
    return valor


class DjenMonitoramentoService(DjenMonitoramentoRepository):
    def __init__(self, djen=None):
        super().__init__()
        if djen is None:
            from gestaolegal.services.djen_service import DJENService

            djen = DJENService()
        self.djen = djen

    def reconciliar_processos(self):
        for oab in self.oabs_legadas():
            self._inserir(
                dict(
                    tipo="oab",
                    valor=f"{oab['numero_oab']}/{oab['uf_oab']}",
                    unidade_id=oab["unidade_id"],
                    tribunais=[],
                    ativo=oab["ativo"],
                    criado_em=agora_utc(),
                )
            )
        # Tombstones preservam pausa/remoção mesmo quando o processo segue ativo.
        rows = self.processos_ativos()
        for numero, unidade in set(rows):
            if normalizar_cnj(numero):
                self._inserir(
                    dict(
                        tipo="processo",
                        valor=numero,
                        unidade_id=unidade,
                        tribunais=[],
                        automatico=True,
                        criado_em=agora_utc(),
                    )
                )
        self.session.commit()

    def listar(self, user, filtros=None):
        filtros = filtros or {}
        tipo = filtros.get("tipo") or None
        if tipo not in (None, "oab", "parte", "processo"):
            raise ValidationException("Tipo de monitoramento inválido")
        ativo = {None: None, "": None, "true": True, "false": False}.get(
            filtros.get("ativo")
        )
        try:
            page = max(1, int(filtros.get("page", 1)))
            per_page = min(100, max(1, int(filtros.get("per_page", 20))))
        except (ValueError, TypeError):
            raise ValidationException("Página inválida")
        # `valor`: o item exato, com a normalização do cadastro (reconhecer o já monitorado).
        valor = filtros.get("valor") or None
        if valor is not None:
            tipo, valor = self.normalizar(dict(tipo=tipo, valor=valor))
        sim = ("1", "true")
        self.reconciliar_processos()
        rows, total, contagem = self.monitores_visiveis(
            RequestContext.get_unidades_visiveis(), tipo, ativo, page, per_page, valor,
            busca=(filtros.get("q") or "").strip(),
            sem_parte=filtros.get("sem_parte") in sim,
            automatico=filtros.get("automatico") in sim,
        )
        resultado = []
        tipos = ("oab", "parte", "processo")
        for row in rows:
            item = dict(row)
            item["criado_em"] = row["criado_em"].isoformat()
            item["ultimo_sucesso"] = (
                row["ultimo_sucesso"].isoformat() if row["ultimo_sucesso"] else None
            )
            resultado.append(item)
        # Monitor por nome: a parte do vínculo (id_parte), mesmo inativa ou de
        # atendido de outra unidade (sem nome), para a tela poder desvincular.
        from gestaolegal.repositories.parte_repository import PartesRepository

        partes = PartesRepository().vinculadas(
            {i["id_parte"] for i in resultado if i.get("id_parte")},
            RequestContext.get_unidades_visiveis(),
        )
        for item in resultado:
            parte = partes.get(item.pop("id_parte", None))
            if item["tipo"] == "parte":
                item["parte"] = parte
        return dict(
            items=resultado,
            total=total,
            page=page,
            per_page=per_page,
            totais={t: sum(n for k, _, n in contagem if k == t) for t in tipos},
            ativos={t: sum(n for k, a, n in contagem if k == t and a) for t in tipos},
        )

    def normalizar(self, corpo):
        tipo = corpo.get("tipo")
        valor = corpo.get("valor")
        if tipo not in ("oab", "parte", "processo") or not isinstance(valor, str):
            raise ValidationException("Informe o tipo e o item para consulta")
        valor = " ".join(valor.split())
        if tipo == "oab":
            partes = valor.split("/")
            if len(partes) != 2:
                raise ValidationException("Informe a OAB no formato 123456/MG")
            numero, uf = self.djen._numero_uf(
                dict(numero_oab=partes[0], uf_oab=partes[1])
            )
            valor = f"{numero}/{uf}"
        elif tipo == "processo":
            valor = normalizar_cnj(valor)
            if not valor:
                raise ValidationException("Informe um número CNJ com 20 dígitos")
        else:
            valor = grafia_parte(valor)
        return tipo, valor

    def criar(self, corpo, user, unidade):
        tipo, valor = self.normalizar(corpo)
        unidade = corpo.get("unidade_id", unidade)
        if isinstance(unidade, bool) or not isinstance(unidade, int):
            raise ValidationException("Unidade inválida")
        permitida = self.unidade_existe(unidade)
        if not permitida or (
            user.urole != "admin" and unidade not in [un.id for un in user.unidades]
        ):
            raise ValidationException("Unidade não encontrada")
        tribunais = self.tribunais_monitor(corpo.get("tribunais"))
        if tipo == "parte" and not tribunais:
            raise ValidationException(
                "Selecione ao menos um tribunal para monitorar o nome"
            )
        if tipo != "parte":
            tribunais = []
        self.travar_monitores()
        existente = self.monitor_da_unidade(tipo, valor, unidade)
        # Incluir não altera um item existente: pausa e tribunais mudam pelas ações dele.
        if existente and not existente["removido"]:
            raise ConflictException(
                "Já monitorado nesta unidade", details=dict(id=existente["id"])
            )
        if existente:
            self.reativar(tipo, valor, unidade, tribunais)
        else:
            self._inserir(
                dict(
                    tipo=tipo,
                    valor=valor,
                    unidade_id=unidade,
                    tribunais=tribunais,
                    criado_em=agora_utc(),
                )
            )
        if tipo == "parte":
            self._vincular_pela_grafia(valor, unidade)
        self.session.commit()
        return self.listar(user, dict(tipo=tipo))

    def tribunais_monitor(self, tribunais):
        """Siglas do monitor, só as aceitas pelo DJEN: sigla desconhecida é recusada
        (a varredura gravaria uma consulta que nunca traz nada)."""
        siglas = self.djen._parametros_busca(
            ["validar"], hoje_brasilia(), hoje_brasilia(), tribunais
        )[3]
        desconhecidas = [s for s in siglas if s not in TRIBUNAIS_DJEN]
        if desconhecidas:
            raise ValidationException(
                f"Tribunal desconhecido: {', '.join(desconhecidas)}", field="tribunal"
            )
        return siglas

    def alterar(self, id, corpo, user, *, unidade, remover=False):
        self.travar_monitores()
        row = self.monitor_visivel(id, user)
        if not row:
            raise NotFoundException(resource="Monitoramento", resource_id=id)
        # O ID não escolhe a unidade: uma tela que ficou na unidade anterior não
        # pausa, retoma nem troca tribunais de um monitor de lá.
        if row["unidade_id"] != unidade:
            raise ConflictException(
                "Este monitoramento é de outra unidade. Escolha essa unidade para alterá-lo.",
                details=dict(unidade_id=row["unidade_id"]),
            )
        edicao = {"valor", "id_parte", "id_atendido"} & corpo.keys()
        if not remover and edicao:
            if row["tipo"] != "parte" or row["removido"]:
                raise ValidationException("Só um nome monitorado pode ser editado")
            if "valor" in corpo:
                self._renomear(row, corpo["valor"], unidade)
            if edicao - {"valor"}:
                self._vincular(row["id"], corpo, unidade)
            if "ativo" not in corpo:
                self.session.commit()
                return
        if not remover and not isinstance(corpo.get("ativo"), bool):
            raise ValidationException("Informe se o monitoramento está ativo")
        valores = dict(ativo=False if remover else corpo["ativo"], removido=remover)
        # Retomar um nome pode trocar os tribunais (página da parte).
        if not remover and row["tipo"] == "parte" and "tribunais" in corpo:
            valores["tribunais"] = self.tribunais_monitor(corpo["tribunais"])
            if not valores["tribunais"]:
                raise ValidationException(
                    "Selecione ao menos um tribunal para monitorar o nome"
                )
        self.mudar_monitor(id, **valores)
        self.session.commit()

    def _renomear(self, row, valor, unidade):
        """Edita a grafia do nome monitorado. Publicações e origens já capturadas
        ficam como estão; o vínculo com a parte (id_parte) também."""
        _, valor = self.normalizar(dict(tipo="parte", valor=valor))
        if valor == row["valor"]:
            return
        existente = self.monitor_da_unidade("parte", valor, unidade)
        if existente and existente["id"] != row["id"]:
            # Removido com a grafia nova só ocupa a UNIQUE: dá lugar ao que muda.
            if not existente["removido"] or not self.apagar_removido(existente["id"]):
                raise ConflictException(
                    "Já monitorado nesta unidade", details=dict(id=existente["id"])
                )
        if not self.renomear_monitor(row["id"], row["valor"], valor):
            raise ConflictException("O monitoramento mudou. Atualize a tela e tente de novo.")

    def _vincular(self, id, corpo, unidade):
        """Vincula (troca) ou desvincula (`id_parte` nulo) a parte do nome. A parte
        precisa ser sugerível na unidade ativa (a regra da busca de partes);
        atendido ainda sem parte (`id_atendido`) vira parte, como na ficha."""
        from gestaolegal.repositories.atendido_repository import AtendidoRepository
        from gestaolegal.repositories.parte_repository import PartesRepository
        from gestaolegal.services.parte_service import ParteService

        def inteiro(v):
            return isinstance(v, int) and not isinstance(v, bool)

        id_parte, id_atendido = corpo.get("id_parte"), corpo.get("id_atendido")
        nao_encontrada = ValidationException("Parte não encontrada nesta unidade", field="id_parte")
        if id_atendido is not None:
            if not inteiro(id_atendido) or not AtendidoRepository().find_by_id(
                id_atendido, unidade_id=unidade
            ):
                raise nao_encontrada
            id_parte = ParteService().parte_do_atendido(id_atendido, "djen_monitoramento")
        elif id_parte is not None and not inteiro(id_parte):
            raise nao_encontrada
        if id_parte is not None and not PartesRepository().sugeriveis_por_id({id_parte}, unidade):
            raise nao_encontrada
        self.mudar_monitor(id, id_parte=id_parte)

    def _vincular_pela_grafia(self, valor, unidade):
        """Monitor novo ou reativado sem parte: vincula se a grafia é nome ou
        variação de uma única parte sugerível (homônimos ficam sem vínculo)."""
        from gestaolegal.repositories.parte_repository import PartesRepository
        from gestaolegal.utils.texto import normalizar_chave

        partes = PartesRepository().por_variacao([valor], unidade).get(normalizar_chave(valor), [])
        if len(partes) == 1:
            self.vincular_se_vazio("parte", valor, unidade, partes[0]["id_parte"])

    def _preparar(
        self,
        tipo,
        valor,
        inicio,
        fim,
        tribunal,
        unidades,
        executor,
        modo,
        execucao=None,
    ):
        parametros = dict(
            valor=valor, de=inicio.isoformat() if inicio else None,
            ate=fim.isoformat() if fim else None, tribunal=tribunal
        )
        if inicio is None:
            parametros["historico_completo"] = True
        consultas = []
        for unidade in unidades:
            id = self.djen.acervo.iniciar_consulta(tipo, parametros, unidade, executor)
            self.mudar_consultas(
                [id], modo=modo, execucao_id=execucao, status="aguardando"
            )
            consultas.append(id)
        self.session.commit()
        return consultas

    def _capturar(
        self,
        tipo,
        valor,
        inicio,
        fim,
        tribunal,
        unidades,
        executor,
        modo,
        execucao=None,
        consultas=None,
    ):
        consultas = consultas or self._preparar(
            tipo, valor, inicio, fim, tribunal, unidades, executor, modo, execucao
        )
        self.mudar_consultas(consultas, status="executando", inicio=agora_utc())
        self.session.commit()
        cliente = self.djen.client
        limite_anterior = cliente.max_paginas
        cliente.max_paginas = None
        anterior = cliente.ao_receber_pagina
        from gestaolegal.models.djen import ResultadoCaptura

        operacional = ResultadoCaptura()
        encontradas = novas = 0

        def pagina(itens):
            nonlocal encontradas, novas
            existentes = self.djen.acervo.por_ids_djen([i.id_djen for i in itens])
            self.djen._recebidas_antes.update(existentes)
            for item in itens:
                anterior_item = self.djen.repo.find_by_id_djen(item.id_djen)
                if anterior_item and (
                    anterior_item.ativo != item.ativo
                    or anterior_item.motivo_cancelamento != item.motivo_cancelamento
                ):
                    self.djen._alteracoes_captura.add(item.id_djen)
                if (
                    anterior_item
                    and anterior_item.ativo
                    and not item.ativo
                    and anterior_item.id_caso
                ):
                    self.djen._ao_cancelar(anterior_item, executor)
                pid = self.djen.acervo.guardar(self.djen._dados_publicacao(item))
                for consulta in consultas:
                    self.djen.acervo.resultado(consulta, pid)
                self.djen.registrar(
                    item,
                    operacional,
                    unidade_padrao=unidades[0],
                    oab_origem=valor if tipo == "oab" else None,
                    executor_id=executor,
                    somente_com_processo=modo != "automatico" or tipo == "parte",
                )
            self.djen._depois_da_fonte()
            # Counters describe committed pages even if a later page fails.
            count = len(itens)
            new = sum(i.id_djen not in existentes for i in itens)
            for consulta in consultas:
                self.mudar_consultas(
                    [consulta], encontradas=encontradas + count, novas=novas + new
                )
            self.session.commit()
            encontradas += count
            novas += new

        cliente.ao_receber_pagina = pagina
        status, mensagem = "ok", None
        try:
            filtros = {}
            if inicio is not None and fim is not None:
                filtros.update(
                    dataDisponibilizacaoInicio=inicio.isoformat(),
                    dataDisponibilizacaoFim=fim.isoformat(),
                )
            if tribunal:
                filtros["siglaTribunal"] = tribunal
            if tipo == "oab":
                filtros["numeroOab"], filtros["ufOab"] = valor.split("/")
            elif tipo == "parte":
                filtros["nomeParte"] = valor
            else:
                filtros["numeroProcesso"] = valor
            cliente._paginar(filtros)
            if cliente.teto_atingido:
                status, mensagem = "parcial", MENSAGEM_TETO
            elif cliente.truncado:
                status, mensagem = (
                    "parcial",
                    "Limite de páginas atingido; o período será repetido.",
                )
        except Exception as erro:
            self.session.rollback()
            self.djen._descartar_pendencias()
            status, mensagem = "erro", str(erro)[:2000]
        finally:
            cliente.ao_receber_pagina = anterior
            cliente.max_paginas = limite_anterior
        for consulta in consultas:
            self.mudar_consultas(
                [consulta], fim=agora_utc(), status=status, mensagem=mensagem
            )
        self.session.commit()
        return dict(
            status=status,
            encontradas=encontradas,
            novas=novas,
            vinculadas=operacional.vinculadas,
            atualizadas=operacional.atualizadas,
            mensagem=mensagem,
            teto_atingido=cliente.teto_atingido,
        )

    def buscar(self, corpo, user, unidade):
        tipo, valor = self.normalizar(corpo)
        historico = corpo.get("historico_completo", False)
        if not isinstance(historico, bool) or (historico and tipo != "processo"):
            raise ValidationException("Histórico completo disponível apenas para processos")
        if historico:
            inicio = fim = None
            tribunais = []
        else:
            _, inicio, fim, tribunais = self.djen._parametros_busca(
                ["validar"], corpo.get("de"), corpo.get("ate"), corpo.get("tribunais")
            )
            if tipo == "processo":
                # O CNJ não limita quais tribunais publicam sobre o processo.
                tribunais = []
        unidade = corpo.get("unidade_id", unidade)
        if not isinstance(unidade, int) or isinstance(unidade, bool):
            raise ValidationException("Unidade inválida")
        unidade_existe = self.unidade_existe(unidade)
        if not unidade_existe or (
            user.urole != "admin" and unidade not in [un.id for un in user.unidades]
        ):
            raise ValidationException("Unidade não encontrada")
        with self.djen.sincronizacoes.trava_da_rotina() as livre:
            if not livre:
                raise BusinessLogicException(
                    "Há uma consulta DJEN em execução. Tente novamente.",
                    "DJEN_EM_EXECUCAO",
                )
            return [
                self._capturar(
                    tipo, valor, inicio, fim, tribunal, [unidade], user.id, "manual"
                )
                for tribunal in tribunais or [None]
            ]

    def executar(self, janela=None):
        self.reconciliar_processos()
        janela = max(1, janela or Config.DJEN_JANELA_DIAS)
        hoje = hoje_brasilia()
        # Caller owns the tenant lock: old unfinished executions cannot still run.
        self.interromper_anteriores()
        inicio = agora_utc()
        id = self.djen.sincronizacoes.registrar(
            dict(
                inicio=inicio,
                status="executando",
                parametros=dict(janela_dias=janela),
                novas=0,
                atualizadas=0,
                vinculadas=0,
            )
        )
        self.session.commit()
        grupos = defaultdict(list)
        rows = self.monitores_ativos()
        ativos = set(self.processos_ativos())
        for row in rows:
            if row["automatico"] and (row["valor"], row["unidade_id"]) not in ativos:
                continue
            for tribunal in row["tribunais"] or [None]:
                grupos[(row["tipo"], row["valor"], tribunal)].append(dict(row))
        resultados, sucessos = [], defaultdict(lambda: True)
        erros = []
        trabalhos = []
        for (tipo, valor, tribunal), itens in grupos.items():
            unidades = sorted({it["unidade_id"] for it in itens})
            if tipo == "processo":
                # `numeroProcesso` devolve o histórico inteiro sem datas, ao custo
                # de uma requisição, igual a uma janela: não há o que fatiar, e
                # consultar tudo cobre o que veio antes do cadastro.
                consultas = self._preparar(
                    tipo, valor, None, None, tribunal, unidades, None, "automatico", id
                )
                trabalhos.append(
                    (tipo, valor, None, None, tribunal, unidades, itens, consultas)
                )
                continue
            inicio_periodo = hoje - timedelta(days=janela - 1)
            for item in itens:
                referencia = item["ultimo_sucesso"] or utc_para_brasilia(item["criado_em"]).date()
                inicio_periodo = min(inicio_periodo, referencia - timedelta(days=1))
            # OAB e parte só filtram por período: janelas de até 30 dias.
            cursor = inicio_periodo
            while cursor <= hoje:
                fim = min(hoje, cursor + timedelta(days=29))
                consultas = self._preparar(
                    tipo, valor, cursor, fim, tribunal, unidades, None, "automatico", id
                )
                trabalhos.append(
                    (tipo, valor, cursor, fim, tribunal, unidades, itens, consultas)
                )
                cursor = fim + timedelta(days=1)
        for tipo, valor, de, ate, tribunal, unidades, itens, consultas in trabalhos:
            res = self._capturar(
                tipo,
                valor,
                de,
                ate,
                tribunal,
                unidades,
                None,
                "automatico",
                id,
                consultas,
            )
            resultados.append(res)
            if res["status"] != "ok":
                erros.append(
                    f"{'OAB' if tipo == 'oab' else tipo} {valor}: {res['mensagem']}"
                )
            for item in itens:
                sucessos[item["id"]] &= res["status"] == "ok"
        for mid, sucesso in sucessos.items():
            if sucesso:
                self.mudar_monitor(mid, ultimo_sucesso=hoje)
                item = next(row for row in rows if row["id"] == mid)
                if item["tipo"] == "processo":
                    self.concluir_processo(item)
        falhas = sum(res["status"] != "ok" for res in resultados)
        status = (
            "ok"
            if not falhas
            else (
                "erro"
                if all(res["status"] == "erro" for res in resultados)
                else "parcial"
            )
        )
        registro = dict(
            inicio=inicio,
            fim=agora_utc(),
            status=status,
            novas=sum(res["novas"] for res in resultados),
            atualizadas=sum(res["atualizadas"] for res in resultados),
            vinculadas=sum(res["vinculadas"] for res in resultados),
            parametros=dict(janela_dias=janela, consultas=len(resultados)),
            mensagem="\n".join(erros)[:4000] or None,
        )
        self.concluir_execucao(id, registro)
        self.session.commit()
        self.limpar_logs()
        return registro
