from gestaolegal.models.base_model import DescricaoRica


class OrientacaoJuridicaCreate(DescricaoRica):
    area_direito: str
    sub_area: str | None = None
    descricao: str
    atendidos_ids: list[int] = []


class OrientacaoJuridicaUpdate(DescricaoRica):
    area_direito: str | None = None
    sub_area: str | None = None
    descricao: str | None = None
    atendidos_ids: list[int] | None = None
