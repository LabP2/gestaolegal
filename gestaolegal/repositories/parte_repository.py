"""Catálogo de partes (docs/plano-partes-processo.md, §2.5).

A parte ligada a um atendido não guarda nome nem documento: `_projecao` lê do
atendido pela FK. É o único lugar que monta essa leitura; lista e filtro de
processos usam `nome_projetado` daqui.
"""

import re
from typing import Any

from sqlalchemy import case, exists, func, insert, null, or_, select, union_all
from sqlalchemy import delete as sql_delete
from sqlalchemy import update as sql_update

from gestaolegal.common import PageParams, PaginatedResult
from gestaolegal.database.tables import (
    atendidos,
    auditoria_cadastro,
    casos,
    djen_comunicacoes,
    parte_nomes,
    partes,
    processo_partes,
    processos,
    unidades,
    usuarios,
)
from gestaolegal.repositories.processo_repository import ProcessoRepository
from gestaolegal.repositories.repository import BaseRepository, filtro_unidade
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.utils.tempo import agora_utc
from gestaolegal.utils.texto import normalizar_chave


def _digitos(coluna):
    return func.replace(func.replace(func.replace(func.replace(
        coluna, ".", ""), "-", ""), "/", ""), " ", "")


# Nome e documento da parte, venham do atendido ou de `partes`.
nome_projetado = func.coalesce(atendidos.c.nome, partes.c.nome)
cpf_projetado = case(
    (partes.c.id_atendido.is_(None), partes.c.cpf), else_=_digitos(atendidos.c.cpf)
)
cnpj_projetado = case(
    (partes.c.id_atendido.is_(None), partes.c.cnpj), else_=_digitos(atendidos.c.cnpj)
)


class PartesRepository(BaseRepository):
    def _junta_atendido(self, origem=partes):
        return origem.outerjoin(
            atendidos,
            (atendidos.c.id == partes.c.id_atendido) & self.no_tenant(atendidos),
        )

    def _projecao(self):
        return select(
            partes.c.id,
            partes.c.tipo,
            partes.c.id_atendido,
            nome_projetado.label("nome"),
            cpf_projetado.label("cpf"),
            cnpj_projetado.label("cnpj"),
            partes.c.obs,
            partes.c.ativo,
            func.coalesce(atendidos.c.sem_triagem, False).label("sem_triagem"),
            atendidos.c.unidade_id.label("unidade_atendido"),
        ).select_from(self._junta_atendido())

    # --- leitura -------------------------------------------------------------

    def por_id(self, id_parte: int, bloquear: bool = False) -> dict[str, Any] | None:
        stmt = self.escopo(self._projecao().where(partes.c.id == id_parte), partes)
        if bloquear:
            stmt = stmt.with_for_update(of=partes)
        row = self.session.execute(stmt).mappings().first()
        return dict(row) if row else None

    def ids_existentes(self, ids: set[int]) -> set[int]:
        return self.ids_do_tenant(partes, ids)

    @staticmethod
    def _sugerivel(unidades: int | list[int]):
        """Parte sem atendido ou com atendido das unidades: o que a busca e a
        sugestão oferecem. Exige a junção de `_junta_atendido`."""
        return partes.c.id_atendido.is_(None) | filtro_unidade(atendidos.c.unidade_id, unidades)

    def sugerivel(self, id_parte: int, unidades: int | list[int]) -> bool:
        stmt = self.escopo(
            select(partes.c.id)
            .select_from(self._junta_atendido())
            .where(partes.c.id == id_parte, self._sugerivel(unidades)),
            partes,
        )
        return self.session.execute(stmt).first() is not None

    def sugeriveis_por_id(
        self, ids: set[int], unidades: int | list[int]
    ) -> dict[int, dict[str, Any]]:
        """Partes ativas e sugeríveis nas unidades, pelo id (vínculo do monitor por nome)."""
        if not ids:
            return {}
        stmt = self.escopo(
            select(partes.c.id.label("id_parte"), partes.c.id_atendido, nome_projetado.label("nome"))
            .select_from(self._junta_atendido())
            .where(partes.c.id.in_(ids), partes.c.ativo.is_(True), self._sugerivel(unidades)),
            partes,
        )
        return {r["id_parte"]: dict(r) for r in self.session.execute(stmt).mappings()}

    def vinculadas(self, ids: set[int], unidades: int | list[int]) -> dict[int, dict[str, Any]]:
        """Partes vinculadas a monitores, ativas ou não. O nome só vai quando a
        parte é sugerível nas unidades (não expõe atendido de outra unidade)."""
        if not ids:
            return {}
        stmt = self.escopo(
            select(
                partes.c.id.label("id_parte"), partes.c.ativo,
                case((self._sugerivel(unidades), nome_projetado), else_=None).label("nome"),
            )
            .select_from(self._junta_atendido())
            .where(partes.c.id.in_(ids)),
            partes,
        )
        return {r["id_parte"]: dict(r) for r in self.session.execute(stmt).mappings()}

    def bloquear_atendido(self, id_atendido: int) -> dict[str, Any] | None:
        stmt = self.escopo(
            select(atendidos.c.id, atendidos.c.cnpj, atendidos.c.pj_constituida)
            .where(atendidos.c.id == id_atendido)
            .with_for_update(),
            atendidos,
        )
        row = self.session.execute(stmt).mappings().first()
        return dict(row) if row else None

    def por_atendido(self, id_atendido: int) -> int | None:
        stmt = self.escopo(
            select(partes.c.id).where(partes.c.id_atendido == id_atendido), partes
        )
        return self.session.execute(stmt).scalar()

    def por_documento(self, campo: str, digitos: str, bloquear: bool = True) -> int | None:
        """Parte sem atendido com este CPF/CNPJ (a UNIQUE garante no máximo uma)."""
        stmt = self.escopo(select(partes.c.id).where(partes.c[campo] == digitos), partes)
        if bloquear:
            stmt = stmt.with_for_update()
        return self.session.execute(stmt).scalar()

    def atendidos_por_documento(
        self, campo: str, digitos: str, bloquear: bool = True
    ) -> list[dict[str, Any]]:
        """Atendidos do tenant inteiro (todas as unidades) com este documento."""
        stmt = self.escopo(
            select(
                atendidos.c.id.label("id_atendido"),
                atendidos.c.nome,
                unidades.c.nome.label("unidade"),
            )
            .join(
                unidades,
                (unidades.c.id == atendidos.c.unidade_id) & self.no_tenant(unidades),
            )
            .where(_digitos(atendidos.c[campo]) == digitos)
            .order_by(atendidos.c.id),
            atendidos,
        )
        if bloquear:
            # Serializa a ligação automática com quem cadastra o mesmo documento.
            stmt = stmt.with_for_update(of=atendidos)
        return [dict(r) for r in self.session.execute(stmt).mappings()]

    def _da_unidade(self):
        return (unidades.c.id == atendidos.c.unidade_id) & self.no_tenant(unidades)

    def buscar(
        self, termo: str, unidades_visiveis: list[int], limite: int = 20
    ) -> list[dict[str, Any]]:
        """Candidatas pelo nome ou variação (§3.5): partes sem atendido ou com
        atendido das unidades visíveis, e atendidos ainda sem parte delas. Deduplica pela
        identidade, nunca pelo nome."""
        padrao = f"%{termo}%"
        chave = f"%{normalizar_chave(termo)}%"
        variacao = exists(
            self.escopo(
                select(parte_nomes.c.id).where(
                    parte_nomes.c.id_parte == partes.c.id,
                    parte_nomes.c.nome_normalizado.like(chave),
                ),
                parte_nomes,
            )
        )
        das_partes = self.escopo(
            select(
                partes.c.id.label("id_parte"),
                partes.c.id_atendido,
                nome_projetado.label("nome"),
                partes.c.tipo,
                func.coalesce(atendidos.c.sem_triagem, False).label("sem_triagem"),
                unidades.c.nome.label("unidade"),  # distingue homônimos de unidades diferentes
            )
            .select_from(self._junta_atendido().outerjoin(unidades, self._da_unidade()))
            .where(
                partes.c.ativo.is_(True),
                self._sugerivel(unidades_visiveis),
                or_(nome_projetado.ilike(padrao), variacao),
            ),
            partes,
        )
        sem_parte = self.escopo(
            select(
                null().label("id_parte"),
                atendidos.c.id.label("id_atendido"),
                atendidos.c.nome,
                case(
                    (or_(_digitos(func.coalesce(atendidos.c.cnpj, "")) != "",
                         atendidos.c.pj_constituida == "sim"), "juridica"),
                    else_="fisica",
                ).label("tipo"),
                atendidos.c.sem_triagem,
                unidades.c.nome.label("unidade"),
            ).select_from(atendidos.join(unidades, self._da_unidade())).where(
                atendidos.c.nome.ilike(padrao),
                atendidos.c.status == 1,
                atendidos.c.unidade_id.in_(unidades_visiveis),
                ~exists(
                    self.escopo(
                        select(partes.c.id).where(partes.c.id_atendido == atendidos.c.id),
                        partes,
                    )
                ),
            ),
            atendidos,
        )
        uniao = union_all(das_partes, sem_parte).subquery()
        stmt = select(uniao).order_by(uniao.c.nome, uniao.c.id_atendido).limit(limite)
        return [dict(r) for r in self.session.execute(stmt).mappings()]

    def tem_publicacoes(self, id_parte: int) -> bool:
        stmt = self.escopo(
            select(djen_comunicacoes.c.id)
            .join(
                processo_partes,
                (processo_partes.c.id_processo == djen_comunicacoes.c.id_processo)
                & self.no_tenant(processo_partes),
            )
            .where(processo_partes.c.id_parte == id_parte)
            .limit(1),
            djen_comunicacoes,
        )
        return self.session.execute(stmt).first() is not None

    def em_caso_do_participante(self, id_parte: int, usuario_id: int) -> bool:
        """A parte está em processo de caso de que o usuário participa."""
        stmt = self.escopo(
            select(processo_partes.c.id)
            .join(
                processos,
                (processos.c.id == processo_partes.c.id_processo)
                & self.no_tenant(processos),
            )
            .join(casos, (casos.c.id == processos.c.id_caso) & self.no_tenant(casos))
            .where(
                processo_partes.c.id_parte == id_parte,
                or_(
                    casos.c.id_orientador == usuario_id,
                    casos.c.id_estagiario == usuario_id,
                    casos.c.id_colaborador == usuario_id,
                    casos.c.id_usuario_responsavel == usuario_id,
                ),
            )
            .limit(1),
            processo_partes,
        )
        return self.session.execute(stmt).first() is not None

    # --- vínculos com processos ---------------------------------------------

    def do_processo(self, processo_id: int) -> list[dict[str, Any]]:
        stmt = self.escopo(
            select(
                processo_partes.c.id,
                processo_partes.c.id_parte,
                processo_partes.c.polo,
                processo_partes.c.lado,
                partes.c.tipo,
                partes.c.id_atendido,
                nome_projetado.label("nome"),
                func.coalesce(atendidos.c.sem_triagem, False).label("sem_triagem"),
                atendidos.c.unidade_id.label("unidade_atendido"),
            )
            .select_from(
                self._junta_atendido(
                    processo_partes.join(
                        partes,
                        (partes.c.id == processo_partes.c.id_parte)
                        & self.no_tenant(partes),
                    )
                )
            )
            .where(processo_partes.c.id_processo == processo_id)
            .order_by(processo_partes.c.id),
            processo_partes,
        )
        return [dict(r) for r in self.session.execute(stmt).mappings()]

    def nomes_dos_processos(self, ids: list[int]) -> dict[int, list[str]]:
        nomes: dict[int, list[str]] = {pid: [] for pid in ids}
        if not ids:
            return nomes
        stmt = self.escopo(
            select(processo_partes.c.id_processo, nome_projetado.label("nome"))
            .select_from(
                self._junta_atendido(
                    processo_partes.join(
                        partes,
                        (partes.c.id == processo_partes.c.id_parte)
                        & self.no_tenant(partes),
                    )
                )
            )
            .where(processo_partes.c.id_processo.in_(ids))
            .order_by(processo_partes.c.id),
            processo_partes,
        )
        for row in self.session.execute(stmt):
            if row.nome not in nomes[row.id_processo]:
                nomes[row.id_processo].append(row.nome)
        return nomes

    def processos_com_nome(self, termo: str):
        """Subconsulta: ids dos processos com parte cujo nome ou variação contém o termo."""
        variacoes = self.escopo(
            select(parte_nomes.c.id_parte).where(
                parte_nomes.c.nome_normalizado.like(f"%{normalizar_chave(termo)}%")
            ),
            parte_nomes,
        )
        return self.escopo(
            select(processo_partes.c.id_processo)
            .select_from(
                self._junta_atendido(
                    processo_partes.join(
                        partes,
                        (partes.c.id == processo_partes.c.id_parte)
                        & self.no_tenant(partes),
                    )
                )
            )
            .where(
                or_(nome_projetado.ilike(f"%{termo}%"), partes.c.id.in_(variacoes))
            ),
            processo_partes,
        )

    def definir_do_processo(self, processo_id: int, vinculos: list[dict[str, Any]]) -> None:
        self.session.execute(
            self.escopo(
                sql_delete(processo_partes).where(processo_partes.c.id_processo == processo_id),
                processo_partes,
            )
        )
        for v in vinculos:
            self.session.execute(
                insert(processo_partes).values(
                    **self.valores(
                        {
                            "id_processo": processo_id,
                            "id_parte": v["id_parte"],
                            # Legado mantido em dia até a fase 5.
                            "id_atendido": v.get("id_atendido"),
                            "polo": v.get("polo"),
                            "lado": v["lado"],
                        }
                    )
                )
            )
        self.session.flush()

    # --- tela de partes (docs/plano-tela-partes.md) --------------------------

    def processos_visiveis(self, unidade_id: int | list[int], participante_id: int | None):
        """Subconsulta: ids dos processos que `GET /api/processos` mostraria
        (qualquer status), pela unidade e, para participante, pelos seus casos."""
        stmt = self.escopo(
            select(processos.c.id).where(filtro_unidade(processos.c.unidade_id, unidade_id)),
            processos,
        )
        if participante_id is not None:
            stmt = stmt.where(
                processos.c.id_caso.in_(ProcessoRepository()._casos_do_participante(participante_id))
            )
        return stmt

    def listar_catalogo(
        self,
        page_params: PageParams,
        visiveis,
        incluir_orfas: bool,
        termo: str | None = None,
        tipo: str | None = None,
        lado: str | None = None,
        vinculo: str | None = None,
        sem_processo: bool = False,
        ordem: str = "nome",
    ) -> PaginatedResult[dict[str, Any]]:
        """Catálogo paginado. Contagem e lados só dos processos visíveis; dos
        demais, só o total (`total_geral`), para o "N em outras unidades"."""
        pp = processo_partes
        visivel = pp.c.id_processo.in_(visiveis)

        def tem_lado(valor: str):
            return func.max(case((visivel & (pp.c.lado == valor), 1), else_=0))

        agg = self.escopo(
            select(
                pp.c.id_parte,
                func.count(func.distinct(case((visivel, pp.c.id_processo)))).label("total"),
                func.count(func.distinct(pp.c.id_processo)).label("geral"),
                tem_lado("representado").label("representado"),
                tem_lado("adversario").label("adversario"),
                tem_lado("interessado").label("interessado"),
            )
            .where(pp.c.id_parte.is_not(None))
            .group_by(pp.c.id_parte),
            pp,
        ).subquery()
        total = func.coalesce(agg.c.total, 0)
        geral = func.coalesce(agg.c.geral, 0)
        stmt = self.escopo(
            select(
                partes.c.id,
                partes.c.tipo,
                partes.c.id_atendido,
                nome_projetado.label("nome"),
                cpf_projetado.label("cpf"),
                cnpj_projetado.label("cnpj"),
                partes.c.ativo,
                func.coalesce(atendidos.c.sem_triagem, False).label("sem_triagem"),
                total.label("total_processos"),
                (geral - total).label("total_processos_outras"),
                func.coalesce(agg.c.representado, 0).label("representado"),
                func.coalesce(agg.c.adversario, 0).label("adversario"),
                func.coalesce(agg.c.interessado, 0).label("interessado"),
                func.count().over().label("total_count"),
            ).select_from(
                self._junta_atendido().outerjoin(agg, agg.c.id_parte == partes.c.id)
            ),
            partes,
        )
        # Só partes com processo visível; órfãs (sem processo nenhum) para quem vê a unidade toda.
        stmt = stmt.where(or_(total > 0, geral == 0) if incluir_orfas else total > 0)
        if sem_processo:
            stmt = stmt.where(geral == 0)
        if tipo:
            stmt = stmt.where(partes.c.tipo == tipo)
        if vinculo == "atendido":
            stmt = stmt.where(partes.c.id_atendido.is_not(None))
        elif vinculo == "avulsa":
            stmt = stmt.where(partes.c.id_atendido.is_(None))
        if lado:
            stmt = stmt.where(agg.c[lado] == 1)
        if termo:
            variacao = exists(
                self.escopo(
                    select(parte_nomes.c.id).where(
                        parte_nomes.c.id_parte == partes.c.id,
                        parte_nomes.c.nome_normalizado.like(f"%{normalizar_chave(termo)}%"),
                    ),
                    parte_nomes,
                )
            )
            condicoes = [nome_projetado.ilike(f"%{termo}%"), variacao]
            digitos = "".join(c for c in termo if c.isdigit())
            if len(digitos) in (11, 14) and not any(c.isalpha() for c in termo):
                condicoes.append((cpf_projetado if len(digitos) == 11 else cnpj_projetado) == digitos)
            stmt = stmt.where(or_(*condicoes))
        if ordem == "processos":
            stmt = stmt.order_by(total.desc(), nome_projetado, partes.c.id)
        else:
            stmt = stmt.order_by(nome_projetado, partes.c.id)
        rows = self.session.execute(self._apply_pagination(stmt, page_params)).mappings().all()
        return PaginatedResult(
            items=[{k: v for k, v in r.items() if k != "total_count"} for r in rows],
            total=rows[0]["total_count"] if rows else 0,
            page=page_params["page"],
            per_page=page_params["per_page"],
        )

    def processos_da_parte(self, id_parte: int, visiveis) -> tuple[list[dict[str, Any]], int]:
        """Vínculos da parte em processos visíveis e quantos processos ficam de fora."""
        pp = processo_partes
        stmt = self.escopo(
            select(
                processos.c.id.label("id_processo"),
                processos.c.numero,
                processos.c.numero_cnj,
                processos.c.identificacao,
                processos.c.status,
                processos.c.id_caso,
                unidades.c.nome.label("unidade"),
                pp.c.polo,
                pp.c.lado,
            )
            .select_from(
                pp.join(processos, (processos.c.id == pp.c.id_processo) & self.no_tenant(processos))
                .join(unidades, (unidades.c.id == processos.c.unidade_id) & self.no_tenant(unidades))
            )
            .where(pp.c.id_parte == id_parte, pp.c.id_processo.in_(visiveis))
            .order_by(processos.c.data_distribuicao.desc(), processos.c.id.desc()),
            pp,
        )
        vinculos = [dict(r) for r in self.session.execute(stmt).mappings()]
        outras = self.session.execute(
            self.escopo(
                select(func.count(func.distinct(pp.c.id_processo))).where(
                    pp.c.id_parte == id_parte, pp.c.id_processo.not_in(visiveis)
                ),
                pp,
            )
        ).scalar_one()
        return vinculos, outras

    # --- escrita da parte ----------------------------------------------------

    def criar(self, dados: dict[str, Any]) -> int:
        result = self.session.execute(
            insert(partes).values(**self.valores({"criado_em": agora_utc(), **dados}))
        )
        self.session.flush()
        return result.lastrowid

    def atualizar(self, id_parte: int, dados: dict[str, Any]) -> None:
        if dados:
            self.session.execute(
                self.escopo(sql_update(partes).where(partes.c.id == id_parte), partes)
                .values(**dados)
            )
            self.session.flush()

    def trocar_atendido_dos_vinculos(self, id_parte: int, id_atendido: int | None) -> None:
        """Mantém `processo_partes.id_atendido` (legado) igual ao da parte."""
        self.session.execute(
            self.escopo(
                sql_update(processo_partes).where(processo_partes.c.id_parte == id_parte),
                processo_partes,
            ).values(id_atendido=id_atendido)
        )

    # --- variações do nome ---------------------------------------------------

    def por_variacao(
        self, grafias: list[str], unidades: int | list[int]
    ) -> dict[str, list[dict[str, Any]]]:
        """Partes ativas sugeríveis nas unidades (`_sugerivel`) cuja variação ou
        nome principal é igual a cada grafia, pela chave sem acento nem caixa
        (`normalizar_chave`). Homônimos ficam todos."""
        chaves = {normalizar_chave(g) for g in grafias} - {""}
        resultado: dict[str, dict[int, dict[str, Any]]] = {c: {} for c in chaves}
        if not chaves:
            return {}
        colunas = (partes.c.id.label("id_parte"), partes.c.id_atendido, nome_projetado.label("nome"))
        pelas_variacoes = self.escopo(
            select(parte_nomes.c.nome_normalizado.label("chave"), *colunas)
            .select_from(
                self._junta_atendido(
                    parte_nomes.join(
                        partes,
                        (partes.c.id == parte_nomes.c.id_parte) & self.no_tenant(partes),
                    )
                )
            )
            .where(
                parte_nomes.c.nome_normalizado.in_(chaves),
                partes.c.ativo.is_(True),
                self._sugerivel(unidades),
            ),
            parte_nomes,
        )
        # O nome principal não tem coluna normalizada: o LIKE troca por "_" as
        # letras que podem ter acento (e os curingas) e o Python confere a chave.
        # shortcut: nome cuja chave muda de tamanho (ß → ss) não casa; basta para nomes em português.
        padroes = {re.sub(r"[aeioucny%_\\]", "_", c) for c in chaves}
        pelo_nome = self.escopo(
            select(*colunas)
            .select_from(self._junta_atendido())
            .where(
                partes.c.ativo.is_(True),
                self._sugerivel(unidades),
                or_(*(nome_projetado.like(x) for x in padroes)),
            ),
            partes,
        )
        linhas = [dict(r) for r in self.session.execute(pelas_variacoes).mappings()]
        for r in self.session.execute(pelo_nome).mappings():
            linhas.append({**r, "chave": normalizar_chave(r["nome"])})
        for dados in linhas:
            chave = dados.pop("chave")
            if chave in resultado:
                resultado[chave].setdefault(dados["id_parte"], dados)
        return {
            c: sorted(v.values(), key=lambda p: (p["nome"] or "", p["id_parte"]))
            for c, v in resultado.items()
        }

    def nomes(self, id_parte: int) -> list[dict[str, Any]]:
        stmt = self.escopo(
            select(parte_nomes.c.id, parte_nomes.c.nome)
            .where(parte_nomes.c.id_parte == id_parte)
            .order_by(parte_nomes.c.nome),
            parte_nomes,
        )
        return [dict(r) for r in self.session.execute(stmt).mappings()]

    def nome_existe(self, id_parte: int, nome: str) -> bool:
        stmt = self.escopo(
            select(parte_nomes.c.id).where(
                parte_nomes.c.id_parte == id_parte,
                parte_nomes.c.nome_normalizado == normalizar_chave(nome),
            ),
            parte_nomes,
        )
        return self.session.execute(stmt).first() is not None

    def adicionar_nome(self, id_parte: int, nome: str) -> int:
        result = self.session.execute(
            insert(parte_nomes).values(
                **self.valores(
                    {"id_parte": id_parte, "nome": nome, "nome_normalizado": normalizar_chave(nome)}
                )
            )
        )
        self.session.flush()
        return result.lastrowid

    def nome_por_id(self, id_parte: int, nome_id: int, bloquear: bool = False) -> dict[str, Any] | None:
        stmt = self.escopo(
            select(parte_nomes.c.id, parte_nomes.c.nome).where(
                parte_nomes.c.id == nome_id, parte_nomes.c.id_parte == id_parte
            ),
            parte_nomes,
        )
        if bloquear:  # leitura atual, não o snapshot do início da transação
            stmt = stmt.with_for_update()
        row = self.session.execute(stmt).mappings().first()
        return dict(row) if row else None

    def nome_existe_outro(self, id_parte: int, nome: str, nome_id: int) -> bool:
        stmt = self.escopo(
            select(parte_nomes.c.id).where(
                parte_nomes.c.id_parte == id_parte,
                parte_nomes.c.nome_normalizado == normalizar_chave(nome),
                parte_nomes.c.id != nome_id,
            ),
            parte_nomes,
        )
        return self.session.execute(stmt).first() is not None

    def nome_em_outra_variacao(self, nome_id: int, nome: str) -> bool:
        """Outra variação do tenant (de qualquer parte ou atendido) com a mesma
        chave, sem acento nem caixa, como a collation do MySQL compara.

        FOR UPDATE: lê o que já foi confirmado e, pelo índice (tenant_id,
        nome_normalizado), segura a chave até o fim da transação, de modo que
        ninguém acrescenta a mesma variação antes de o monitor mudar."""
        stmt = self.escopo(
            select(parte_nomes.c.id).where(
                parte_nomes.c.nome_normalizado == normalizar_chave(nome),
                parte_nomes.c.id != nome_id,
            ),
            parte_nomes,
        )
        return self.session.execute(stmt.with_for_update()).first() is not None

    def atualizar_nome(self, nome_id: int, nome: str) -> None:
        self.session.execute(
            self.escopo(
                sql_update(parte_nomes).where(parte_nomes.c.id == nome_id), parte_nomes
            ).values(nome=nome, nome_normalizado=normalizar_chave(nome))
        )

    def remover_nome(self, id_parte: int, nome_id: int) -> dict[str, Any] | None:
        stmt = self.escopo(
            select(parte_nomes.c.id, parte_nomes.c.nome).where(
                parte_nomes.c.id == nome_id, parte_nomes.c.id_parte == id_parte
            ),
            parte_nomes,
        )
        row = self.session.execute(stmt).mappings().first()
        if row:
            self.session.execute(
                self.escopo(
                    sql_delete(parte_nomes).where(parte_nomes.c.id == nome_id), parte_nomes
                )
            )
        return dict(row) if row else None

    # --- auditoria -----------------------------------------------------------

    def auditar(
        self,
        entidade: str,
        id_entidade: int,
        id_parte: int | None,
        origem: str,
        acao: str,
        antes: Any = None,
        depois: Any = None,
    ) -> None:
        try:
            unidade_id = RequestContext.get_unidade_ativa()
            usuario_id = RequestContext.get_current_user().id
        except RuntimeError:
            unidade_id = usuario_id = None
        self.session.execute(
            insert(auditoria_cadastro).values(
                **self.valores(
                    {
                        "unidade_id": unidade_id,
                        "id_usuario": usuario_id,
                        "entidade": entidade,
                        "id_entidade": id_entidade,
                        "id_parte": id_parte,
                        "origem": origem,
                        "acao": acao,
                        "antes": antes,
                        "depois": depois,
                        "criado_em": agora_utc(),
                    }
                )
            )
        )

    def auditoria_da_parte(self, id_parte: int) -> list[dict[str, Any]]:
        t = auditoria_cadastro
        stmt = self.escopo(
            select(t.c.id, t.c.criado_em, t.c.id_usuario, usuarios.c.nome.label("autor"),
                   t.c.unidade_id, t.c.entidade, t.c.id_entidade, t.c.origem, t.c.acao,
                   t.c.antes, t.c.depois)
            .select_from(t.outerjoin(
                usuarios, (usuarios.c.id == t.c.id_usuario) & self.no_tenant(usuarios)))
            .where(t.c.id_parte == id_parte)
            .order_by(t.c.id.desc()),
            t,
        )
        return [dict(r) for r in self.session.execute(stmt).mappings()]
