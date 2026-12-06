"""Etiquetas de processo: catálogo do NPJ, compartilhado pelas unidades.

Criar, renomear, mudar a cor, apagar e unir: só `PAPEIS_ETIQUETA`. Aplicar
etiqueta existente a um processo segue a régua de edição do processo
(`ProcessoService.definir_etiquetas`).
"""

from typing import Any

from gestaolegal.database.tables import etiquetas
from gestaolegal.exceptions import (
    ForbiddenException,
    NotFoundException,
    ValidationException,
)
from gestaolegal.models.user import UserInfo
from gestaolegal.repositories.etiqueta_repository import EtiquetaRepository
from gestaolegal.utils.texto import normalizar_chave

PAPEIS_ETIQUETA = ("admin", "prof", "orient")
# Nomes da paleta do front (web/src/lib/types/etiqueta.ts).
CORES_ETIQUETA = ("cinza", "vermelho", "laranja", "amarelo", "verde", "azul", "roxo", "rosa")
TAMANHO_NOME = 50


def _nome(valor: Any) -> str:
    if not isinstance(valor, str):
        raise ValidationException("Informe o nome da etiqueta", field="nome")
    nome = " ".join(valor.split())
    if not nome:
        raise ValidationException("Informe o nome da etiqueta", field="nome")
    if len(nome) > TAMANHO_NOME:
        raise ValidationException(
            f"O nome tem no máximo {TAMANHO_NOME} caracteres", field="nome"
        )
    return nome


def _cor(valor: Any) -> str | None:
    if valor in (None, ""):
        return None
    if valor not in CORES_ETIQUETA:
        raise ValidationException("Cor inválida", field="cor")
    return valor


def _ids(valor: Any, campo: str) -> list[int]:
    if not isinstance(valor, list) or not all(
        isinstance(i, int) and not isinstance(i, bool) for i in valor
    ):
        raise ValidationException("Lista de etiquetas inválida", field=campo)
    return list(dict.fromkeys(valor))


class EtiquetaService:
    def __init__(self):
        self.repository = EtiquetaRepository()

    @staticmethod
    def _exigir_gestor(user: UserInfo) -> None:
        if user.urole not in PAPEIS_ETIQUETA:
            raise ForbiddenException()

    def _existente(self, id: int) -> dict[str, Any]:
        etiqueta = self.repository.find_by_id(id)
        if etiqueta is None:
            raise NotFoundException(resource="Etiqueta", resource_id=id)
        return etiqueta

    def _conferir_unico(self, nome: str, exceto: int | None = None) -> str:
        chave = normalizar_chave(nome)
        existente = self.repository.por_nome_normalizado(chave)
        if existente and existente["id"] != exceto:
            raise ValidationException(
                f'Já existe a etiqueta "{existente["nome"]}".', field="nome"
            )
        return chave

    def listar(self) -> list[dict[str, Any]]:
        return self.repository.listar()

    def criar(self, corpo: dict[str, Any], user: UserInfo) -> dict[str, Any]:
        self._exigir_gestor(user)
        nome = _nome(corpo.get("nome"))
        id = self.repository.create(
            {
                "nome": nome,
                "nome_normalizado": self._conferir_unico(nome),
                "cor": _cor(corpo.get("cor")),
            }
        )
        return self._existente(id)

    def atualizar(self, id: int, corpo: dict[str, Any], user: UserInfo) -> dict[str, Any]:
        self._exigir_gestor(user)
        self._existente(id)
        dados: dict[str, Any] = {}
        if "nome" in corpo:
            dados["nome"] = _nome(corpo["nome"])
            dados["nome_normalizado"] = self._conferir_unico(dados["nome"], exceto=id)
        if "cor" in corpo:
            dados["cor"] = _cor(corpo["cor"])
        if dados:
            self.repository.update(id, dados)
        return self._existente(id)

    def excluir(self, id: int, user: UserInfo) -> None:
        self._exigir_gestor(user)
        self._existente(id)
        self.repository.delete([id])

    def unir(self, destino: int, origens: Any, user: UserInfo) -> dict[str, Any]:
        self._exigir_gestor(user)
        self._existente(destino)
        ids = [i for i in _ids(origens, "origens") if i != destino]
        if not ids:
            raise ValidationException("Escolha as etiquetas a unir", field="origens")
        if self.repository.ids_do_tenant(etiquetas, ids) != set(ids):
            raise ValidationException("Etiqueta não encontrada", field="origens")
        self.repository.unir(destino, ids)
        return self._existente(destino)

    def conferir_ids(self, valor: Any) -> set[int]:
        """Ids de etiquetas existentes no NPJ; senão 400 genérico."""
        ids = set(_ids(valor, "etiquetas"))
        if self.repository.ids_do_tenant(etiquetas, ids) != ids:
            raise ValidationException("Etiqueta não encontrada", field="etiquetas")
        return ids
