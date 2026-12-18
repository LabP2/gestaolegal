from pydantic import BaseModel as PydanticBaseModel
from pydantic import ConfigDict, field_validator

from gestaolegal.utils.texto_rico import limpar_descricao


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(from_attributes=True)


class DescricaoRica(BaseModel):
    """Input com `descricao` em texto rico: grava só o HTML limpo."""

    @field_validator("descricao", check_fields=False)
    @classmethod
    def descricao_limpa(cls, value):
        return limpar_descricao(value)
