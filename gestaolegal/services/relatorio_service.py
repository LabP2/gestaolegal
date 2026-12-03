import logging
from datetime import datetime, timedelta

from gestaolegal.exceptions import ValidationException
from gestaolegal.repositories.relatorio_repository import RelatorioRepository
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.utils.tempo import brasilia_para_utc, utc_para_brasilia

logger = logging.getLogger(__name__)


class RelatorioService:
    repository: RelatorioRepository

    def __init__(self):
        self.repository = RelatorioRepository()

    @staticmethod
    def _unidade() -> list[int]:
        # Relatórios são leitura: no modo "todas", somam as unidades do usuário.
        return RequestContext.get_unidades_visiveis()

    @staticmethod
    def _parse_range(data_inicio: str, data_final: str) -> tuple[datetime, datetime]:
        try:
            inicio = datetime.strptime(data_inicio, "%Y-%m-%d")
            # Exclusive upper bound = final date + 1 day, so the whole final day is included.
            fim = datetime.strptime(data_final, "%Y-%m-%d") + timedelta(days=1)
        except (ValueError, TypeError):
            raise ValidationException(
                "Datas inválidas. Use o formato AAAA-MM-DD.", field="data_inicio"
            )
        if fim <= inicio:
            raise ValidationException(
                "A data final deve ser maior ou igual à data inicial.",
                field="data_final",
            )
        # As datas são dias de Brasília; os instantes no banco estão em UTC.
        # Colunas de data pura usam `.date()` destes limites, que não muda.
        return brasilia_para_utc(inicio), brasilia_para_utc(fim)

    @staticmethod
    def _parse_areas(areas: str | None) -> list[str] | None:
        if not areas:
            return None
        parsed = [a for a in areas.split(",") if a and a != "todas"]
        return parsed or None

    def casos_cadastrados(
        self, data_inicio: str, data_final: str, areas: str | None
    ) -> dict:
        inicio, fim = self._parse_range(data_inicio, data_final)
        rows = self.repository.casos_cadastrados_por_area(
            inicio, fim, self._parse_areas(areas), unidade_id=self._unidade()
        )
        return {"items": rows, "total": sum(r["quantidade"] for r in rows)}

    def casos_por_status(
        self, data_inicio: str, data_final: str, areas: str | None
    ) -> dict:
        inicio, fim = self._parse_range(data_inicio, data_final)
        rows = self.repository.casos_por_status(
            inicio, fim, self._parse_areas(areas), unidade_id=self._unidade()
        )
        return {"items": rows, "total": sum(r["quantidade"] for r in rows)}

    def casos_por_orientacao(
        self, data_inicio: str, data_final: str, areas: str | None
    ) -> dict:
        inicio, fim = self._parse_range(data_inicio, data_final)
        rows = self.repository.orientacoes_por_area(
            inicio, fim, self._parse_areas(areas), unidade_id=self._unidade()
        )
        return {"items": rows, "total": sum(r["quantidade"] for r in rows)}

    # --- dashboard --------------------------------------------------------------

    @staticmethod
    def _parse_id(valor: str | None, campo: str) -> int | None:
        if not valor:
            return None
        try:
            return int(valor)
        except ValueError:
            raise ValidationException("Usuário inválido.", field=campo)

    def dashboard(
        self,
        data_inicio: str,
        data_final: str,
        areas: str | None,
        orientador: str | None,
        estagiario: str | None,
    ) -> dict:
        """Carga atual por estagiário e totais do período, na unidade ativa.

        A área corta as contagens. Orientador e estagiário só escolhem quais
        linhas aparecem: a carga de cada uma continua inteira, para que ninguém
        sobrecarregado pareça livre.
        """
        id_orientador = self._parse_id(orientador, "orientador")
        id_estagiario = self._parse_id(estagiario, "estagiario")
        casos_area = self.casos_cadastrados(data_inicio, data_final, areas)
        orientacoes_area = self.casos_por_orientacao(data_inicio, data_final, areas)
        areas_filtro = self._parse_areas(areas)
        unidade_id = self._unidade()

        em_andamento = self.repository.casos_em_andamento(unidade_id)
        com_caso = {c["id_estagiario"] for c in em_andamento} - {None}
        orientadores = {c["id_orientador"] for c in em_andamento} - {None}
        usuarios = self.repository.usuarios_do_dashboard(
            unidade_id, com_caso | orientadores
        )

        linhas = {
            u["id"]: {
                "id_usuario": u["id"],
                "nome": u["nome"],
                "ativos": 0,
                "aguardando": 0,
                "total": 0,
                "disponivel": bool(u["status"] and u["vinculado"]),
            }
            for u in usuarios
            if u["id"] in com_caso
            or (u["urole"] == "estag_direito" and u["status"] and u["vinculado"])
        }
        sem_estagiario = 0
        do_orientador = set()
        for caso in em_andamento:
            if caso["id_orientador"] == id_orientador:
                do_orientador.add(caso["id_estagiario"])
            if areas_filtro and caso["area_direito"] not in areas_filtro:
                continue
            if caso["id_estagiario"] is None:
                sem_estagiario += caso["quantidade"]
                continue
            linha = linhas[caso["id_estagiario"]]
            aguardando = caso["situacao_deferimento"] == "aguardando_deferimento"
            linha["aguardando" if aguardando else "ativos"] += caso["quantidade"]
            linha["total"] += caso["quantidade"]

        carga = [
            linha
            for linha in linhas.values()
            if (id_orientador is None or linha["id_usuario"] in do_orientador)
            and (id_estagiario is None or linha["id_usuario"] == id_estagiario)
        ]
        # A consulta já vem por nome e id; a ordenação estável mantém o desempate.
        carga.sort(key=lambda linha: -linha["total"])

        filtro_pessoa = id_orientador is not None or id_estagiario is not None
        return {
            "totais": {
                "casos": casos_area["total"],
                "orientacoes": orientacoes_area["total"],
                "usuarios_ativos": sum(
                    1 for u in usuarios if u["status"] and u["vinculado"]
                ),
            },
            "carga": carga,
            "sem_estagiario": None if filtro_pessoa else sem_estagiario,
            "casos_por_area": casos_area["items"],
            "orientacoes_por_area": orientacoes_area["items"],
            "opcoes": {
                "orientadores": [
                    {"id": u["id"], "nome": u["nome"]}
                    for u in usuarios
                    if u["id"] in orientadores
                ],
                "estagiarios": [
                    {"id": u["id"], "nome": u["nome"]}
                    for u in usuarios
                    if u["id"] in linhas
                ],
            },
        }

    # --- horários de chegada e saída -----------------------------------------

    @staticmethod
    def _parse_usuarios(usuarios: str | None) -> list[int] | None:
        """Lista de ids separada por vírgula; vazio ou "todos" = sem filtro."""
        if not usuarios or usuarios == "todos":
            return None
        try:
            ids = [int(u) for u in usuarios.split(",") if u.strip()]
        except ValueError:
            raise ValidationException(
                "Usuários inválidos. Informe ids separados por vírgula.",
                field="usuarios",
            )
        return ids or None

    def horarios(self, data_inicio: str, data_final: str, usuarios: str | None) -> dict:
        """Relatório "Horário de chegada e saída dos usuários" da v2.

        Junta o ponto diário (registro_entrada) e os dias de plantão marcados no
        período, com a situação da conferência de cada linha.
        """
        inicio, fim = self._parse_range(data_inicio, data_final)
        ids = self._parse_usuarios(usuarios)
        unidade_id = self._unidade()

        presencas = [
            {
                "id": p["id"],
                "id_usuario": p["id_usuario"],
                "nome": p["nome"],
                "urole": p["urole"],
                "data": utc_para_brasilia(p["data_entrada"]).date().isoformat(),
                "entrada": utc_para_brasilia(p["data_entrada"]).strftime("%H:%M"),
                "saida": utc_para_brasilia(p["data_saida"]).strftime("%H:%M"),
                "confirmacao": p["confirmacao"],
            }
            for p in self.repository.presencas_no_periodo(
                inicio, fim, ids, unidade_id=unidade_id
            )
        ]
        plantoes = [
            {
                "id": m["id"],
                "id_usuario": m["id_usuario"],
                "nome": m["nome"],
                "urole": m["urole"],
                "data": m["data_marcada"].isoformat(),
                "confirmacao": m["confirmacao"],
            }
            for m in self.repository.plantoes_no_periodo(
                inicio, fim, ids, unidade_id=unidade_id
            )
        ]
        return {
            "presencas": presencas,
            "plantoes": plantoes,
            "total_presencas": len(presencas),
            "total_plantoes": len(plantoes),
        }
