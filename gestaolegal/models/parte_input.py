"""Entrada das rotas de partes (docs/plano-partes-processo.md, §7.1)."""

from typing import Literal

from pydantic import Field, StrictBool, field_validator

from gestaolegal.models.base_model import BaseModel

TipoParte = Literal["fisica", "juridica", "orgao_publico"]


class _Aparar(BaseModel):
    @field_validator("nome", "cpf", "cnpj", "obs", mode="before", check_fields=False)
    @classmethod
    def aparar(cls, value: object) -> object:
        if isinstance(value, str):
            return " ".join(value.split()) or None
        return value


class ParteNovaInput(_Aparar):
    """Parte sem atendido, gravada junto com o processo (`partes[].nova`)."""

    tipo: TipoParte
    nome: str = Field(min_length=1, max_length=150)
    cpf: str | None = Field(default=None, max_length=14)
    cnpj: str | None = Field(default=None, max_length=18)
    obs: str | None = None


class ParteCreateInput(ParteNovaInput):
    """`POST /api/partes/conferir`: consulta antes de montar a parte nova."""

    # Só para o aviso: um atendido posto como adversário (§3.4).
    lado: Literal["representado", "adversario", "interessado"] | None = None


class ParteUpdateInput(_Aparar):
    """`PUT /api/partes/<id>`: ausente fica como está; `null` explícito limpa
    (exceto `nome` e `tipo`)."""

    tipo: TipoParte | None = None
    nome: str | None = Field(default=None, max_length=150)
    cpf: str | None = Field(default=None, max_length=14)
    cnpj: str | None = Field(default=None, max_length=18)
    obs: str | None = None
    ativo: StrictBool | None = None
