from pydantic import BaseModel as PydanticBaseModel
from pydantic import ConfigDict, computed_field, field_validator

from gestaolegal.utils.texto_rico import descricao_em_texto, limpar_descricao


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(from_attributes=True)


class DescricaoRica(BaseModel):
    """Input com `descricao` em texto rico: grava só o HTML limpo."""

    @field_validator("descricao", check_fields=False)
    @classmethod
    def descricao_limpa(cls, value):
        return limpar_descricao(value)

    # Vai junto no model_dump: create/update gravam a coluna de busca com a descrição.
    @computed_field  # type: ignore[prop-decorator]
    @property
    def descricao_busca(self) -> str | None:
        descricao = getattr(self, "descricao", None)
        return None if descricao is None else descricao_em_texto(descricao)
