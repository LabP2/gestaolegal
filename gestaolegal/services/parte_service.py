"""Partes do processo (docs/plano-partes-processo.md, §3).

Regras que precisam de revisão humana (§3.3): quem edita a identidade de uma
parte, inclusive de atendido de outra unidade, e a auditoria que cobre isso.

- `PAPEIS_SEM_CASO` editam qualquer parte do tenant.
- `PAPEIS_PARTICIPANTE` editam só partes de processos de casos de que
  participam.
- Desvincular parte de atendido: só `admin` (decisão 15).
- Ativar e inativar a parte: só `admin`, como o atendido.
- Toda alteração de identidade grava `auditoria_cadastro` na mesma transação
  (a sessão da requisição faz o commit no fim).
"""

import logging
from datetime import date, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError

from gestaolegal.common import PageParams
from gestaolegal.exceptions import (
    ConflictException,
    ForbiddenException,
    NotFoundException,
    ValidationException,
)
from gestaolegal.models.parte_input import (
    ParteCreateInput,
    ParteNovaInput,
    ParteUpdateInput,
)
from gestaolegal.models.user import UserInfo
from gestaolegal.repositories.atendido_repository import AtendidoRepository
from gestaolegal.repositories.parte_repository import PartesRepository
from gestaolegal.utils.cpf import cpf_valido, so_digitos
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.utils.texto import normalizar_chave

logger = logging.getLogger(__name__)

# Mesmas réguas de processo_service.py (importadas lá também).
PAPEIS_SEM_CASO = ("admin", "prof", "orient", "colab_proj")
PAPEIS_PARTICIPANTE = ("estag_direito", "colab_ext")
PAPEIS_DESVINCULAR = ("admin",)
PAPEIS_AUDITORIA = ("admin",)
PAPEIS_ATIVAR = ("admin",)
CAMPOS_IDENTIDADE = ("tipo", "id_atendido", "nome", "cpf", "cnpj", "obs")
CAMPOS_EDITAVEIS = CAMPOS_IDENTIDADE + ("ativo",)
TIPOS = ("fisica", "juridica", "orgao_publico")
LADOS = ("representado", "adversario", "interessado")


def _formatar(digitos: str) -> str:
    """Como o cadastro de atendido grava: 000.000.000-00 e 00.000.000/0000-00."""
    d = digitos
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def documento(valor: str | None, campo: str) -> str | None:
    """CPF ou CNPJ só com dígitos, validado; None continua None."""
    if valor is None:
        return None
    digitos = so_digitos(valor)
    if campo == "cpf":
        if not cpf_valido(valor):
            raise ValidationException("CPF inválido", field="cpf")
    elif len(digitos) != 14 or not digitos.isascii():
        raise ValidationException("CNPJ inválido", field="cnpj")
    return digitos


def conferir_documentos(tipo: str, cpf: str | None, cnpj: str | None) -> None:
    """A parte tem CPF ou CNPJ, nunca os dois, conforme o tipo."""
    if cpf and cnpj:
        raise ValidationException("Informe CPF ou CNPJ, não os dois", field="cnpj")
    if tipo == "fisica" and cnpj:
        raise ValidationException("Pessoa física não tem CNPJ: informe o CPF", field="cnpj")
    if tipo != "fisica" and cpf:
        raise ValidationException(
            "Pessoa jurídica ou órgão público não tem CPF: informe o CNPJ", field="cpf"
        )


def grafia_do_monitor(nome: str) -> str:
    """Como o monitor por nome grava o `valor` (DjenMonitoramentoService.normalizar)."""
    return " ".join(nome.split()).upper()


def mascarar(digitos: str | None) -> str | None:
    """Mostra só o miolo: ***.456.789-** e **.345.678/0001-**."""
    if not digitos:
        return None
    d = digitos
    if len(d) == 11:
        return f"***.{d[3:6]}.{d[6:9]}-**"
    if len(d) == 14:
        return f"**.{d[2:5]}.{d[5:8]}/{d[8:12]}-**"
    return None  # legado fora do formato: não arrisca mostrar


def _so_digitos_ou_none(valor: str | None, tamanho: int) -> str | None:
    digitos = so_digitos(valor or "")
    return digitos if len(digitos) == tamanho else None


class ParteService:
    def __init__(self):
        self.repo = PartesRepository()
        self.atendidos = AtendidoRepository()

    # --- autorização ---------------------------------------------------------

    def pode_editar(self, id_parte: int, user: UserInfo) -> bool:
        if user.urole in PAPEIS_SEM_CASO:
            return True
        if user.urole in PAPEIS_PARTICIPANTE:
            return self.repo.em_caso_do_participante(id_parte, user.id)
        return False

    def _exigir_edicao(self, id_parte: int, user: UserInfo) -> dict[str, Any]:
        try:  # "Todas as unidades" é só consulta: recusa antes de qualquer outra regra.
            RequestContext.get_unidade_ativa()
        except RuntimeError:
            pass  # fora de requisição (script): a auditoria grava sem unidade
        parte = self.repo.por_id(id_parte, bloquear=True)
        if parte is None:
            raise NotFoundException(resource="Parte", resource_id=id_parte)
        if not self.pode_editar(id_parte, user):
            raise ForbiddenException()
        return parte

    @staticmethod
    def ficha_visivel(unidade_atendido: int | None) -> bool:
        return unidade_atendido is not None and unidade_atendido in (
            RequestContext.get_unidades_visiveis()
        )

    # --- criação sob demanda (§3.1) -----------------------------------------

    def parte_do_atendido(self, id_atendido: int, origem: str) -> int:
        """A parte do atendido; cria se ainda não existe. Não faz commit.

        A linha do atendido fica travada até o fim da transação: duas
        requisições não criam duas partes (a UNIQUE recusaria a segunda)."""
        atendido = self.repo.bloquear_atendido(id_atendido)
        if atendido is None:
            raise ValidationException("Parte não encontrada", field="partes")
        existente = self.repo.por_atendido(id_atendido)
        if existente:
            return existente
        tipo = (
            "juridica"
            if so_digitos(atendido["cnpj"] or "") or atendido["pj_constituida"] == "sim"
            else "fisica"
        )
        id_parte = self.repo.criar(
            {"tipo": tipo, "id_atendido": id_atendido, "id_criado_por": self._usuario()}
        )
        self.repo.auditar(
            "parte", id_parte, id_parte, origem, "criar",
            depois={"id_atendido": id_atendido, "tipo": tipo},
        )
        return id_parte

    @staticmethod
    def _usuario() -> int | None:
        try:
            return RequestContext.get_current_user().id
        except RuntimeError:
            return None

    # --- leitura -------------------------------------------------------------

    def _saida(self, parte: dict[str, Any], user: UserInfo) -> dict[str, Any]:
        pode = self.pode_editar(parte["id"], user)
        saida = {k: v for k, v in parte.items() if k != "unidade_atendido"}
        saida["sem_triagem"] = bool(parte["sem_triagem"])
        saida["ativo"] = bool(parte["ativo"])
        saida["pode_editar"] = pode
        saida["ficha_visivel"] = self.ficha_visivel(parte["unidade_atendido"])
        if not pode:
            # Documentos só para quem pode editar (§3.3).
            saida["cpf"] = saida["cnpj"] = None
        return saida

    def _exigir_leitura(self, id_parte: int, user: UserInfo) -> None:
        """Participante só abre parte de processo dos seus casos (decisão do
        dono sobre a F1 do PR #472); os demais papéis, qualquer parte do tenant."""
        if not self.repo.ids_existentes({id_parte}):
            raise NotFoundException(resource="Parte", resource_id=id_parte)
        if user.urole in PAPEIS_PARTICIPANTE and not self.repo.em_caso_do_participante(
            id_parte, user.id
        ):
            raise ForbiddenException()

    def detalhe(self, id_parte: int, user: UserInfo) -> dict[str, Any]:
        self._exigir_leitura(id_parte, user)
        parte = self.repo.por_id(id_parte)
        assert parte is not None
        saida = self._saida(parte, user)
        saida["nomes"] = self.repo.nomes(id_parte)
        return saida

    def buscar(self, termo: str | None, doc: str | None) -> list[dict[str, Any]]:
        """Candidatas (§3.5): por nome/variação ou por documento."""
        if doc:
            digitos = so_digitos(doc)
            campo = "cpf" if len(digitos) == 11 else "cnpj" if len(digitos) == 14 else None
            if campo is None:
                raise ValidationException("Documento inválido", field="documento")
            resultado = [
                {**self._candidata_atendido(a["id_atendido"]), "unidade": a["unidade"]}
                for a in self.repo.atendidos_por_documento(campo, digitos, bloquear=False)
            ]
            id_parte = self.repo.por_documento(campo, digitos, bloquear=False)
            if id_parte:
                parte = self.repo.por_id(id_parte)
                assert parte is not None
                resultado.append({
                    "id_parte": id_parte, "id_atendido": None, "nome": parte["nome"],
                    "tipo": parte["tipo"], "sem_triagem": False,
                })
            return resultado
        termo = " ".join((termo or "").split())
        if len(termo) < 2:
            raise ValidationException("Digite ao menos 2 letras", field="q")
        return [
            {**r, "sem_triagem": bool(r["sem_triagem"])}
            for r in self.repo.buscar(termo[:100], RequestContext.get_unidades_visiveis())
        ]

    def _candidata_atendido(self, id_atendido: int) -> dict[str, Any]:
        atendido = self.atendidos.find_by_id(id_atendido)
        assert atendido is not None
        return {
            "id_parte": self.repo.por_atendido(id_atendido),
            "id_atendido": id_atendido,
            "nome": atendido.nome,
            "tipo": "juridica" if so_digitos(atendido.cnpj or "") else "fisica",
            "sem_triagem": bool(atendido.sem_triagem),
        }

    # --- documento único e ligação automática (§3.4) ------------------------

    def _dono_do_documento(
        self, campo: str, digitos: str, lado: str | None, ignorar_parte: int | None = None,
        bloquear: bool = True,
    ) -> tuple[str, int, dict[str, Any] | None] | None:
        """("atendido", id_atendido, aviso) ou ("parte", id_parte, aviso), ou None."""
        candidatos = self.repo.atendidos_por_documento(campo, digitos, bloquear=bloquear)
        if len(candidatos) > 1:
            raise ConflictException(
                "Há mais de um atendido com este documento. Escolha qual é a parte.",
                details={"field": campo, "candidatos": candidatos},
            )
        if candidatos:
            a = candidatos[0]
            mensagem = (
                f"O documento é de {a['nome']}, atendido da unidade {a['unidade']}: "
                "a parte é esse cadastro."
            )
            if lado == "adversario":
                mensagem += " Atenção: um atendido está sendo posto como adversário."
            return "atendido", a["id_atendido"], {
                "codigo": "documento_de_atendido",
                "id_atendido": a["id_atendido"],
                "nome": a["nome"],
                "unidade": a["unidade"],
                "mensagem": mensagem,
            }
        existente = self.repo.por_documento(campo, digitos, bloquear=bloquear)
        if existente and existente != ignorar_parte:
            return "parte", existente, {
                "codigo": "parte_existente",
                "mensagem": "Já havia uma parte com este documento; ela foi reaproveitada.",
            }
        return None

    # --- cadastro de parte sem atendido --------------------------------------
    # A parte sem atendido só é gravada junto com o processo (`criar_avulsa`):
    # cancelar o formulário não deixa parte no catálogo.

    @staticmethod
    def _documentos(dados: ParteNovaInput) -> tuple[str | None, str | None]:
        cpf, cnpj = documento(dados.cpf, "cpf"), documento(dados.cnpj, "cnpj")
        conferir_documentos(dados.tipo, cpf, cnpj)
        return cpf, cnpj

    def conferir(self, dados: ParteCreateInput, user: UserInfo) -> dict[str, Any]:
        """Consulta, sem gravar: a candidata quando o documento já tem dono
        (parte ou atendido), com o aviso; senão `candidata` nula."""
        if user.urole not in PAPEIS_SEM_CASO + PAPEIS_PARTICIPANTE:
            raise ForbiddenException()
        # Parte do cadastro de processo, que "Todas as unidades" não permite.
        RequestContext.get_unidade_ativa()
        cpf, cnpj = self._documentos(dados)
        dono = (
            self._dono_do_documento("cpf" if cpf else "cnpj", cpf or cnpj or "", dados.lado, bloquear=False)
            if cpf or cnpj
            else None
        )
        if dono is None:
            return {"candidata": None, "aviso": None}
        if dono[0] == "atendido":
            return {"candidata": self._candidata_atendido(dono[1]), "aviso": dono[2]}
        parte = self.repo.por_id(dono[1])
        assert parte is not None
        candidata = {
            "id_parte": dono[1], "id_atendido": parte["id_atendido"], "nome": parte["nome"],
            "tipo": parte["tipo"], "sem_triagem": bool(parte["sem_triagem"]),
        }
        return {"candidata": candidata, "aviso": dono[2]}

    def criar_avulsa(self, dados: ParteNovaInput, origem: str) -> int:
        """Grava a parte sem atendido na transação do processo. Não faz commit.

        O documento é conferido de novo aqui: entre o diálogo e o salvamento,
        outra pessoa pode tê-lo cadastrado."""
        cpf, cnpj = self._documentos(dados)
        campo = "cpf" if cpf else "cnpj"
        if (cpf or cnpj) and self._dono_do_documento(campo, cpf or cnpj or "", None):
            raise ConflictException(
                f"O {campo.upper()} de {dados.nome} foi cadastrado por outra pessoa enquanto "
                "o processo era preenchido. Remova a parte nova e busque-a pelo nome ou "
                "cadastre de novo para reaproveitar o cadastro existente.",
                details={"field": campo},
            )
        registro = {
            "tipo": dados.tipo, "nome": dados.nome, "cpf": cpf, "cnpj": cnpj,
            "obs": dados.obs, "id_criado_por": self._usuario(),
        }
        try:
            id_parte = self.repo.criar(registro)
        except IntegrityError as e:
            # Duas gravações simultâneas com o mesmo documento: a UNIQUE recusa a
            # segunda. A requisição desfaz a transação inteira no erro.
            raise ConflictException(
                f"Outra pessoa acabou de cadastrar uma parte com este {campo.upper()}. "
                "Remova a parte nova e busque-a pelo nome.",
                details={"field": campo},
            ) from e
        self.repo.auditar(
            "parte", id_parte, id_parte, origem, "criar",
            depois={k: v for k, v in registro.items() if k != "id_criado_por"},
        )
        return id_parte

    # --- edição transparente (§3.2) ------------------------------------------

    def editar(self, id_parte: int, dados: ParteUpdateInput, user: UserInfo) -> dict[str, Any]:
        parte = self._exigir_edicao(id_parte, user)
        campos = dados.model_fields_set
        for obrigatorio in ("nome", "tipo"):
            if obrigatorio in campos and getattr(dados, obrigatorio) is None:
                raise ValidationException("Campo obrigatório", field=obrigatorio)
        if "ativo" in campos:
            if user.urole not in PAPEIS_ATIVAR:
                raise ForbiddenException()
            if dados.ativo is None:
                raise ValidationException("Campo obrigatório", field="ativo")
        antes = {k: parte[k] for k in CAMPOS_EDITAVEIS}
        aviso = None
        locais = {c: getattr(dados, c) for c in ("tipo", "obs", "ativo") if c in campos}
        # Só confere quando tipo ou documento mudam de fato: o cadastro antigo em
        # conflito continua editável nos demais campos.
        final = (
            locais.get("tipo", parte["tipo"]),
            *(documento(getattr(dados, c), c) if c in campos else parte[c] for c in ("cpf", "cnpj")),
        )
        if final != (parte["tipo"], parte["cpf"], parte["cnpj"]):
            conferir_documentos(*final)
        if parte["id_atendido"]:
            self._editar_atendido(parte["id_atendido"], dados, campos)
        else:
            if "nome" in campos:
                locais["nome"] = dados.nome
            for campo in ("cpf", "cnpj"):
                if campo in campos:
                    locais[campo] = documento(getattr(dados, campo), campo)
            novo = next(
                ((c, locais[c]) for c in ("cpf", "cnpj") if locais.get(c) and locais[c] != parte[c]),
                None,
            )
            dono = self._dono_do_documento(*novo, None, ignorar_parte=id_parte) if novo else None
            if dono and dono[0] == "parte":
                raise ValidationException(
                    "Já existe outra parte com este documento", field=novo[0]
                )
            if dono:
                self.repo.atualizar(
                    id_parte, {k: v for k, v in locais.items() if k in ("tipo", "obs", "ativo")}
                )
                self.ligar(id_parte, dono[1], user, origem="tela_partes")
                return {"parte": self.detalhe(id_parte, user), "aviso": dono[2]}
        self.repo.atualizar(id_parte, locais)
        atual = self.repo.por_id(id_parte)
        assert atual is not None
        self._guardar_nome_antigo(id_parte, antes["nome"], atual["nome"])
        depois = {k: atual[k] for k in CAMPOS_EDITAVEIS}
        if depois != antes:
            ligada = parte["id_atendido"] is not None
            self.repo.auditar(
                "atendido" if ligada else "parte",
                parte["id_atendido"] if ligada else id_parte,
                id_parte, "tela_partes", "editar", antes, depois,
            )
        return {"parte": self.detalhe(id_parte, user), "aviso": aviso}

    def _editar_atendido(self, id_atendido: int, dados: ParteUpdateInput, campos: set[str]) -> None:
        """Grava no atendido, inclusive de outra unidade (§3.3), com as
        validações do cadastro: CPF válido e único na unidade do atendido."""
        atendido = self.atendidos.find_by_id(id_atendido)
        assert atendido is not None
        mudancas: dict[str, Any] = {}
        if "nome" in campos:
            if len(dados.nome or "") > 80:
                raise ValidationException("Nome com mais de 80 caracteres", field="nome")
            mudancas["nome"] = dados.nome
        if "cpf" in campos:
            cpf = documento(dados.cpf, "cpf")
            if cpf and cpf != so_digitos(atendido.cpf or ""):
                if self.atendidos.id_por_cpf(cpf, atendido.unidade_id, ignorar_id=id_atendido):
                    raise ValidationException(
                        "Já existe um cadastro com este CPF na unidade do atendido", field="cpf"
                    )
            mudancas["cpf"] = _formatar(cpf) if cpf else None
        if "cnpj" in campos:
            cnpj = documento(dados.cnpj, "cnpj")
            mudancas["cnpj"] = _formatar(cnpj) if cnpj else None
        if mudancas:
            self.atendidos.update(id_atendido, mudancas)

    def _guardar_nome_antigo(self, id_parte: int, antigo: str | None, novo: str | None) -> None:
        """Renomear: o nome antigo vira variação quando o DJEN pode precisar dele."""
        if not antigo or normalizar_chave(antigo) == normalizar_chave(novo):
            return
        if not (self.repo.nomes(id_parte) or self.repo.tem_publicacoes(id_parte)):
            return
        if not self.repo.nome_existe(id_parte, antigo):
            self.repo.adicionar_nome(id_parte, antigo[:150])

    # --- transições (§3.6) ---------------------------------------------------

    def ligar(self, id_parte: int, id_atendido: Any, user: UserInfo, origem: str = "tela_partes") -> dict[str, Any]:
        """Parte sem atendido passa a ler do atendido. O `lado` dos processos
        não muda: é vínculo cadastral, não representação."""
        if isinstance(id_atendido, bool) or not isinstance(id_atendido, int):
            raise ValidationException("Informe o atendido", field="id_atendido")
        parte = self._exigir_edicao(id_parte, user)
        if parte["id_atendido"] is not None:
            raise ValidationException("A parte já está ligada a um atendido")
        atendido = self.atendidos.find_by_id(id_atendido)
        if atendido is None:
            raise ValidationException("Atendido não encontrado", field="id_atendido")
        if self.repo.por_atendido(id_atendido):
            raise ValidationException(
                "Este atendido já é outra parte; junte as duas pela revisão de cadastro",
                field="id_atendido",
            )
        if normalizar_chave(parte["nome"]) != normalizar_chave(atendido.nome) and not (
            self.repo.nome_existe(id_parte, parte["nome"])
        ):
            self.repo.adicionar_nome(id_parte, parte["nome"])
        self.repo.atualizar(
            id_parte, {"id_atendido": id_atendido, "nome": None, "cpf": None, "cnpj": None}
        )
        self.repo.trocar_atendido_dos_vinculos(id_parte, id_atendido)
        self.repo.auditar(
            "parte", id_parte, id_parte, origem, "ligar",
            {k: parte[k] for k in CAMPOS_IDENTIDADE}, {"id_atendido": id_atendido},
        )
        return self.detalhe(id_parte, user)

    def desvincular(self, id_parte: int, user: UserInfo) -> dict[str, Any]:
        """Correção de cadastro indevido (só admin): copia nome e documento do
        atendido para a parte e solta o vínculo. O atendido não é inativado aqui."""
        if user.urole not in PAPEIS_DESVINCULAR:
            raise ForbiddenException()
        parte = self._exigir_edicao(id_parte, user)
        if parte["id_atendido"] is None:
            raise ValidationException("A parte não está ligada a um atendido")
        atendido = self.atendidos.find_by_id(parte["id_atendido"])
        assert atendido is not None
        cpf = _so_digitos_ou_none(atendido.cpf, 11)
        cnpj = _so_digitos_ou_none(atendido.cnpj, 14)
        if cpf and cnpj:
            cpf, cnpj = (None, cnpj) if parte["tipo"] == "juridica" else (cpf, None)
        for campo, valor in (("cpf", cpf), ("cnpj", cnpj)):
            if valor and self.repo.por_documento(campo, valor):
                raise ConflictException(
                    "Outra parte sem atendido já tem este documento", details={"field": campo}
                )
        novos = {"id_atendido": None, "nome": atendido.nome, "cpf": cpf, "cnpj": cnpj}
        self.repo.atualizar(id_parte, novos)
        self.repo.trocar_atendido_dos_vinculos(id_parte, None)
        self.repo.auditar(
            "parte", id_parte, id_parte, "tela_partes", "desvincular",
            {k: parte[k] for k in CAMPOS_IDENTIDADE}, novos,
        )
        return self.detalhe(id_parte, user)

    # --- variações do nome (§2.3) --------------------------------------------

    # A variação serve para reconhecer e sugerir a parte. Monitorar no DJEN é
    # uma chave por variação: um monitor por nome da unidade ativa
    # (`djen_monitoramentos`, tipo "parte"), achado pela grafia. Assim os
    # monitores cadastrados antes, na tela do DJEN, aparecem na variação igual.

    def nomes(self, id_parte: int, user: UserInfo) -> list[dict[str, Any]]:
        self._exigir_leitura(id_parte, user)
        return self.com_monitor(self.repo.nomes(id_parte), id_parte)

    @staticmethod
    def _monitores(nomes: list[str], id_parte: int) -> dict[str, dict[str, Any]] | None:
        """Monitores das grafias na unidade ativa; None se o usuário não gere o
        DJEN, se o DJEN está desligado ou sem unidade ativa ("todas")."""
        from gestaolegal.repositories.djen_monitoramento_repository import (
            DjenMonitoramentoRepository,
        )
        from gestaolegal.repositories.tenant_repository import TenantRepository
        from gestaolegal.services.djen_service import PAPEIS_GESTAO

        try:
            user = RequestContext.get_current_user()
            unidade = RequestContext.get_unidade_ativa()
        except (RuntimeError, ValidationException):
            return None
        if user.urole not in PAPEIS_GESTAO or not TenantRepository().djen_ativo(
            RequestContext.get_tenant()
        ):
            return None
        return DjenMonitoramentoRepository().monitores_de_nomes(
            unidade, [grafia_do_monitor(n) for n in nomes], id_parte
        )

    def com_monitor(self, nomes: list[dict[str, Any]], id_parte: int) -> list[dict[str, Any]]:
        monitores = self._monitores([n["nome"] for n in nomes], id_parte)
        if monitores is None:
            return nomes
        # Pela chave sem acento: no MySQL (collation _ai_ci) a busca acha o monitor
        # "JOSE" para a variação "José", e o `valor` gravado é o do monitor.
        por_chave = {normalizar_chave(v): mon for v, mon in monitores.items()}
        return [{**n, "monitor": por_chave.get(normalizar_chave(n["nome"]))} for n in nomes]

    @staticmethod
    def _exigir_sem_monitor(nome: str, id_parte: int) -> None:
        """Integridade, não apresentação: vale para qualquer papel e confere todas
        as unidades do tenant. A mensagem não diz em qual unidade está o monitor."""
        from gestaolegal.repositories.djen_monitoramento_repository import (
            DjenMonitoramentoRepository,
        )

        if DjenMonitoramentoRepository().nome_monitorado(grafia_do_monitor(nome), id_parte):
            raise ValidationException(
                "Esta variação é monitorada no DJEN: o monitoramento precisa ser desligado"
                " antes (por quem gere o DJEN, em cada unidade que o usa)",
                field="nome",
            )

    def _monitor_segue_o_nome(
        self, nome_id: int, antigo: str, novo: str, id_parte: int, origem: str
    ) -> None:
        """Editar a variação leva junto os monitores (ativos ou pausados) da grafia
        antiga, em todas as unidades do tenant, com os mesmos tribunais e estado.
        As publicações já capturadas ficam como estão.

        Ordem: trava, lê com FOR UPDATE, confere permissão e conflitos, e só
        então grava, com cada escrita condicionada ao estado lido. O rollback de
        resposta de erro é do handler global (handlers.py); conferir antes não
        substitui a trava contra requisições simultâneas."""
        from gestaolegal.repositories.djen_monitoramento_repository import (
            DjenMonitoramentoRepository,
        )
        from gestaolegal.services.djen_monitoramento_service import grafia_parte
        from gestaolegal.services.djen_service import PAPEIS_GESTAO

        de, para = grafia_do_monitor(antigo), grafia_do_monitor(novo)
        if de == para:
            return
        djen = DjenMonitoramentoRepository()  # `editar_nome` já travou os monitores
        # O monitor vinculado a outra parte não segue a edição desta.
        monitores = djen.monitores_do_nome(de, id_parte)
        if not monitores:
            return
        # Mudar o que outra unidade vigia exige gerir o DJEN em todas as afetadas.
        user = RequestContext.get_current_user()
        afetadas = {mon["unidade_id"] for mon in monitores}
        if user.urole not in PAPEIS_GESTAO or (
            user.urole != "admin" and not afetadas <= {un.id for un in user.unidades}
        ):
            raise ForbiddenException()
        # O monitor é achado pela grafia: outra variação com o mesmo nome usa o
        # mesmo monitor, e movê-lo deixaria a outra sem vigilância.
        if self.repo.nome_em_outra_variacao(nome_id, antigo):
            raise ConflictException(
                "Outra variação cadastrada usa este mesmo nome monitorado no DJEN."
                " Para não deixá-la sem monitoramento, quem gere o DJEN precisa resolver antes",
                details={"field": "nome"},
            )
        try:
            para = grafia_parte(novo)
        except ValidationException as e:
            raise ValidationException(
                f"{e.message} para continuar monitorado no DJEN", field="nome"
            ) from e
        movidos = {mon["id"] for mon in monitores}
        ocupados = [o for o in djen.grafia_nas_unidades(para, list(afetadas)) if o["id"] not in movidos]
        conflito = ConflictException(
            "O nome novo já tem monitoramento próprio no DJEN. Para não duplicar,"
            " quem gere o DJEN precisa remover um dos dois monitoramentos antes",
            details={"field": "nome"},
        )
        if any(not o["removido"] for o in ocupados):
            raise conflito  # não diz em qual unidade, como a trava da remoção
        try:
            # Removido com a grafia nova só ocupa a UNIQUE: dá lugar ao que muda.
            for o in ocupados:
                if not djen.apagar_removido(o["id"]):
                    raise conflito
                sucessor = next(mon["id"] for mon in monitores if mon["unidade_id"] == o["unidade_id"])
                self.repo.auditar(
                    "djen_monitoramento", o["id"], id_parte, origem, "apagar_removido",
                    antes={k: str(v) if isinstance(v, (date, datetime)) else v
                           for k, v in o.items() if k != "tenant_id"},
                    depois={"substituido_por": sucessor},
                )
            for mon in monitores:
                if not djen.renomear_monitor(mon["id"], mon["valor"], para):
                    raise conflito
                self.repo.auditar(
                    "djen_monitoramento", mon["id"], id_parte, origem, "renomear",
                    antes={"valor": mon["valor"], "unidade_id": mon["unidade_id"]},
                    depois={"valor": para, "unidade_id": mon["unidade_id"]},
                )
            djen.session.flush()
        except IntegrityError as e:
            djen.session.rollback()
            raise conflito from e
        except ConflictException:
            djen.session.rollback()
            raise

    def _nome_valido(self, id_parte: int, nome_parte: str | None, nome: Any, nome_id: int | None = None) -> str:
        if not isinstance(nome, str) or not " ".join(nome.split()):
            raise ValidationException("Informe o nome", field="nome")
        nome = " ".join(nome.split())
        if len(nome) > 150:
            raise ValidationException("Nome com mais de 150 caracteres", field="nome")
        repetido = (
            self.repo.nome_existe_outro(id_parte, nome, nome_id)
            if nome_id
            else self.repo.nome_existe(id_parte, nome)
        )
        if normalizar_chave(nome) == normalizar_chave(nome_parte) or repetido:
            raise ValidationException("Este nome já está cadastrado", field="nome")
        return nome

    def adicionar_nome(self, id_parte: int, nome: Any, origem: str, user: UserInfo | None = None) -> list[dict[str, Any]]:
        """`user` None: quem chama já conferiu a permissão (tela do atendido)."""
        parte = self._exigir_edicao(id_parte, user) if user else self.repo.por_id(id_parte)
        assert parte is not None
        nome = self._nome_valido(id_parte, parte["nome"], nome)
        nome_id = self.repo.adicionar_nome(id_parte, nome)
        self.repo.auditar("parte_nome", nome_id, id_parte, origem, "criar", depois={"nome": nome})
        return self.com_monitor(self.repo.nomes(id_parte), id_parte)

    def editar_nome(
        self, id_parte: int, nome_id: int, nome: Any, origem: str, user: UserInfo | None = None
    ) -> list[dict[str, Any]]:
        from gestaolegal.repositories.djen_monitoramento_repository import (
            DjenMonitoramentoRepository,
        )

        # Ordem das travas, sempre: parte, unidades (monitores), variações. A
        # variação é lida depois delas e com FOR UPDATE: uma leitura simples
        # devolveria o snapshot e perderia a edição que outra requisição confirmou.
        parte = self._exigir_edicao(id_parte, user) if user else self.repo.por_id(id_parte, bloquear=True)
        assert parte is not None
        DjenMonitoramentoRepository().travar_monitores()
        atual = self.repo.nome_por_id(id_parte, nome_id, bloquear=True)
        if atual is None:
            raise NotFoundException(resource="Nome", resource_id=nome_id)
        nome = self._nome_valido(id_parte, parte["nome"], nome, nome_id)
        if nome != atual["nome"]:
            self._monitor_segue_o_nome(nome_id, atual["nome"], nome, id_parte, origem)
            self.repo.atualizar_nome(nome_id, nome)
            self.repo.auditar(
                "parte_nome", nome_id, id_parte, origem, "editar",
                antes={"nome": atual["nome"]}, depois={"nome": nome},
            )
        return self.com_monitor(self.repo.nomes(id_parte), id_parte)

    def remover_nome(self, id_parte: int, nome_id: int, origem: str, user: UserInfo | None = None) -> None:
        from gestaolegal.repositories.djen_monitoramento_repository import (
            DjenMonitoramentoRepository,
        )

        if user:
            self._exigir_edicao(id_parte, user)
        # Mesma ordem de `editar_nome`; ninguém liga o monitor nem renomeia no meio.
        DjenMonitoramentoRepository().travar_monitores()
        atual = self.repo.nome_por_id(id_parte, nome_id, bloquear=True)
        if atual is None:
            raise NotFoundException(resource="Nome", resource_id=nome_id)
        self._exigir_sem_monitor(atual["nome"], id_parte)
        removido = self.repo.remover_nome(id_parte, nome_id)
        assert removido is not None
        self.repo.auditar(
            "parte_nome", nome_id, id_parte, origem, "remover", antes={"nome": removido["nome"]}
        )

    # --- tela de partes (docs/plano-tela-partes.md) --------------------------

    def _visiveis(self, user: UserInfo, unidades: list[int]):
        if user.urole not in PAPEIS_SEM_CASO + PAPEIS_PARTICIPANTE:
            raise ForbiddenException()
        participante = None if user.urole in PAPEIS_SEM_CASO else user.id
        return self.repo.processos_visiveis(unidades, participante)

    def listar(
        self,
        user: UserInfo,
        unidades: list[int],
        page_params: PageParams,
        q: str | None = None,
        tipo: str | None = None,
        lado: str | None = None,
        vinculo: str | None = None,
        sem_processo: bool = False,
        ordem: str | None = None,
    ) -> dict[str, Any]:
        for campo, valor, validos in (
            ("tipo", tipo, TIPOS),
            ("lado", lado, LADOS),
            ("vinculo", vinculo, ("atendido", "avulsa")),
            ("ordem", ordem, ("nome", "processos")),
        ):
            if valor and valor not in validos:
                raise ValidationException("Valor inválido", field=campo)
        termo = " ".join((q or "").split())[:100] or None
        resultado = self.repo.listar_catalogo(
            page_params,
            self._visiveis(user, unidades),
            incluir_orfas=user.urole in PAPEIS_SEM_CASO,
            termo=termo,
            tipo=tipo,
            lado=lado,
            vinculo=vinculo,
            sem_processo=sem_processo,
            ordem=ordem or "nome",
        )
        itens = []
        for r in resultado.items:
            itens.append({
                "id": r["id"],
                "nome": r["nome"],
                "tipo": r["tipo"],
                "id_atendido": r["id_atendido"],
                "sem_triagem": bool(r["sem_triagem"]),
                "ativo": bool(r["ativo"]),
                # Lista sempre mascarada (plano, P2); inteiro só no detalhe, para quem edita.
                "documento_mascarado": mascarar(r["cpf"] or r["cnpj"]),
                "total_processos": r["total_processos"],
                "total_processos_outras": r["total_processos_outras"],
                "lados": [lado_ for lado_ in LADOS if r[lado_]],
            })
        resultado.items = itens
        return resultado.to_dict()

    def processos(self, id_parte: int, user: UserInfo, unidades: list[int]) -> dict[str, Any]:
        """Processos visíveis da parte; dos outros, só a contagem (plano, P3)."""
        visiveis = self._visiveis(user, unidades)
        self._exigir_leitura(id_parte, user)
        vinculos, outras = self.repo.processos_da_parte(id_parte, visiveis)
        for v in vinculos:
            v["status"] = bool(v["status"])
        return {"processos": vinculos, "outras": outras}

    # --- auditoria (§2.4) -----------------------------------------------------

    def auditoria(self, id_parte: int, user: UserInfo) -> list[dict[str, Any]]:
        if user.urole not in PAPEIS_AUDITORIA:
            raise ForbiddenException()
        if not self.repo.ids_existentes({id_parte}):
            raise NotFoundException(resource="Parte", resource_id=id_parte)
        return self.repo.auditoria_da_parte(id_parte)
