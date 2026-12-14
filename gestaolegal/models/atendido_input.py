from dataclasses import dataclass
from datetime import date
from typing import Any

from pydantic import Field, StrictBool, field_validator, model_validator

from gestaolegal.models.base_model import BaseModel
from gestaolegal.models.endereco import Endereco


@dataclass
class ListAtendido:
    id: int
    nome: str
    cpf: str | None
    telefone: str | None
    celular: str | None
    email: str | None
    data_nascimento: date | None
    status: bool
    is_assistido: bool
    sem_triagem: bool

    endereco: Endereco | None
    # Mostrado na lista quando o usuário vê "Todas as unidades".
    unidade_id: int | None = None


REPRESENTANTE = (
    "nome_repres_legal",
    "cpf_repres_legal",
    "contato_repres_legal",
    "rg_repres_legal",
    "nascimento_repres_legal",
)


class AtendidoCreateInput(BaseModel):
    nome: str
    data_nascimento: date
    cpf: str | None = None
    cnpj: str | None = None
    telefone: str | None = None
    celular: str
    email: str = ""
    estado_civil: str
    como_conheceu: str
    indicacao_orgao: str | None = None
    procurou_outro_local: str
    procurou_qual_local: str | None = None
    obs: str | None = None
    pj_constituida: str
    # Estrito: descartar_escondidos decide por `is True` antes da conversão de tipos.
    repres_legal: StrictBool | None = None
    nome_repres_legal: str | None = None
    cpf_repres_legal: str | None = None
    contato_repres_legal: str | None = None
    rg_repres_legal: str | None = None
    nascimento_repres_legal: date | None = None
    pretende_constituir_pj: str | None = None

    logradouro: str
    # Opcionais (#365); a coluna é NOT NULL, então ausente vira "".
    numero: str = ""
    complemento: str | None = None
    bairro: str = ""
    cep: str
    cidade: str
    estado: str

    @model_validator(mode="before")
    @classmethod
    def descartar_escondidos(cls, dados: Any) -> Any:
        """Cadastro novo (#365): o que a tela esconde para as respostas dadas
        não é gravado, nem validado (antes da conversão de tipos)."""
        if not isinstance(dados, dict):
            return dados
        dados = dict(dados)
        pj = dados.get("pj_constituida")
        escondidos: list[str] = []
        if dados.get("como_conheceu") != "orgaos_pub":
            escondidos.append("indicacao_orgao")
        if dados.get("procurou_outro_local") != "sim":
            escondidos.append("procurou_qual_local")
        if pj != "sim":
            escondidos += ["repres_legal", *REPRESENTANTE]
        elif dados.get("repres_legal") is True:
            escondidos += REPRESENTANTE
        if pj != "nao":
            escondidos.append("pretende_constituir_pj")
        for campo in escondidos:
            dados.pop(campo, None)
        return dados

    @field_validator(
        "cnpj", "pretende_constituir_pj", "nascimento_repres_legal", "procurou_qual_local", mode="before"
    )
    @classmethod
    def vazio_e_nulo(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    @field_validator("numero", "bairro", mode="before")
    @classmethod
    def nulo_e_vazio(cls, value: object) -> object:
        return "" if value is None else value


class AtendidoUpdateInput(BaseModel):
    nome: str | None = None
    data_nascimento: date | None = None
    cpf: str | None = None
    cnpj: str | None = None
    telefone: str | None = None
    celular: str | None = None
    email: str | None = None
    estado_civil: str | None = None
    como_conheceu: str | None = None
    indicacao_orgao: str | None = None
    procurou_outro_local: str | None = None
    procurou_qual_local: str | None = None
    obs: str | None = None
    pj_constituida: str | None = None
    repres_legal: bool | None = None
    nome_repres_legal: str | None = None
    cpf_repres_legal: str | None = None
    contato_repres_legal: str | None = None
    rg_repres_legal: str | None = None
    nascimento_repres_legal: date | None = None
    pretende_constituir_pj: str | None = None

    logradouro: str | None = None
    numero: str | None = None
    complemento: str | None = None
    bairro: str | None = None
    cep: str | None = None
    cidade: str | None = None
    estado: str | None = None


class AtendidoSimplificadoInput(BaseModel):
    """Parte cadastrada sem triagem (processo sem caso): só nome, documento e
    observação. Marca `sem_triagem`."""

    nome: str = Field(min_length=1, max_length=80)
    cpf: str | None = Field(default=None, max_length=14)
    cnpj: str | None = Field(default=None, max_length=18)
    obs: str | None = None

    @field_validator("nome", "cpf", "cnpj", "obs", mode="before")
    @classmethod
    def aparar(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value
