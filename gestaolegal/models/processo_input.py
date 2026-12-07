from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING, Literal

from pydantic import Field, field_validator, model_validator

from gestaolegal.models.base_model import BaseModel
from gestaolegal.models.parte_input import ParteNovaInput

if TYPE_CHECKING:
    pass


class ProcessoNumeroInput(BaseModel):
    numero: str | None = Field(default=None, max_length=25)

    @field_validator("numero", mode="before")
    @classmethod
    def normalizar_numero(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip() or None
        return value

    # O link vira href na tela: outro esquema (javascript:, data:) roda no site.
    @field_validator("link", mode="before", check_fields=False)
    @classmethod
    def exigir_link_http(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            return None
        if not value.lower().startswith(("http://", "https://")):
            raise ValueError("Link deve começar com http:// ou https://")
        return value


class ProcessoCreateInput(ProcessoNumeroInput):
    especie: str
    identificacao: str | None = None
    vara: str | None = None
    link: str | None = None
    probabilidade: str | None = None
    posicao_assistido: str | None = None
    valor_causa_inicial: Decimal | None = Field(
        default=None, max_digits=15, decimal_places=2
    )
    valor_causa_atual: Decimal | None = Field(
        default=None, max_digits=15, decimal_places=2
    )
    data_distribuicao: date | None = None
    data_transito_em_julgado: date | None = None
    obs: str | None = None
    id_caso: int | None = None
    status: bool = True


class ProcessoUpdateInput(ProcessoNumeroInput):
    especie: str | None = None
    identificacao: str | None = None
    vara: str | None = None
    link: str | None = None
    probabilidade: str | None = None
    posicao_assistido: str | None = None
    valor_causa_inicial: Decimal | None = Field(
        default=None, max_digits=15, decimal_places=2
    )
    valor_causa_atual: Decimal | None = Field(
        default=None, max_digits=15, decimal_places=2
    )
    data_distribuicao: date | None = None
    data_transito_em_julgado: date | None = None
    obs: str | None = None
    id_caso: int | None = None
    status: bool | None = None


class ParteInput(BaseModel):
    """Vínculo de parte com o processo (docs/plano-partes-processo.md, §7.1).

    `id_parte`, `id_atendido` (cria a parte sob demanda) ou `nova` (parte sem
    atendido, criada na mesma transação), e o `lado`, obrigatório em todo
    vínculo novo ou editado."""

    id_parte: int | None = None
    id_atendido: int | None = None
    nova: ParteNovaInput | None = None
    polo: Literal["ativo", "passivo", "outro"] | None = None
    lado: Literal["representado", "adversario", "interessado"]
    # CPF/CNPJ informado no cadastro da parte: permite incluir atendido de outra
    # unidade achado pelo documento (§3.4), sem expor os demais por id.
    documento: str | None = Field(default=None, max_length=20)

    @model_validator(mode="after")
    def exigir_id(self) -> "ParteInput":
        if [self.id_parte, self.id_atendido, self.nova].count(None) != 2:
            raise ValueError("Informe id_parte, id_atendido ou nova")
        return self


class ProcessoSemCasoInput(ProcessoCreateInput):
    """`POST /api/processos`: processo sem caso, com ao menos uma parte."""

    partes: list[ParteInput] = Field(min_length=1)

    @field_validator("id_caso")
    @classmethod
    def sem_caso(cls, value: int | None) -> int | None:
        if value is not None:
            raise ValueError("Processo sem caso não recebe id_caso")
        return value


class ProcessoDjenInput(ProcessoSemCasoInput):
    """Importação explícita do DJEN permite identificar as partes posteriormente."""

    partes: list[ParteInput] = Field(default_factory=list)
