from pydantic import Field

from gestaolegal.models.base_model import BaseModel


# Os max_length seguem as colunas de `usuarios` e `enderecos`: acima disso o
# MySQL recusa a gravação e a API respondia 500 em vez de 400.
class UserCreateInput(BaseModel):
    email: str = Field(max_length=80)
    urole: str = Field(max_length=50)
    nome: str = Field(max_length=60)
    sexo: str = Field(max_length=60)
    rg: str = Field(max_length=18)
    cpf: str = Field(max_length=14)
    profissao: str = Field(max_length=45)
    estado_civil: str = Field(max_length=45)
    nascimento: str
    telefone: str | None = Field(max_length=18)
    celular: str = Field(max_length=18)
    oab: str | None = Field(max_length=30)
    obs: str | None = Field(max_length=1000)
    data_entrada: str
    data_saida: str | None
    matricula: str | None = Field(max_length=45)
    bolsista: bool
    tipo_bolsa: str | None = Field(max_length=50)
    horario_atendimento: str | None = Field(max_length=30)
    suplente: str | None = Field(max_length=30)
    ferias: str | None = Field(max_length=150)
    cert_atuacao_DAJ: str = Field(max_length=3)
    inicio_bolsa: str | None
    fim_bolsa: str | None

    logradouro: str = Field(max_length=100)
    numero: str = Field(max_length=8)
    complemento: str | None = Field(default=None, max_length=100)
    bairro: str = Field(max_length=100)
    cep: str = Field(max_length=9)
    cidade: str = Field(max_length=100)
    estado: str = Field(max_length=100)

    unidade_ids: list[int] = Field(min_length=1)


class UserUpdateInput(BaseModel):
    email: str | None = Field(default=None, max_length=80)
    urole: str | None = Field(default=None, max_length=50)
    nome: str | None = Field(default=None, max_length=60)
    sexo: str | None = Field(default=None, max_length=60)
    rg: str | None = Field(default=None, max_length=18)
    cpf: str | None = Field(default=None, max_length=14)
    profissao: str | None = Field(default=None, max_length=45)
    estado_civil: str | None = Field(default=None, max_length=45)
    nascimento: str | None = None
    telefone: str | None = Field(default=None, max_length=18)
    celular: str | None = Field(default=None, max_length=18)
    oab: str | None = Field(default=None, max_length=30)
    obs: str | None = Field(default=None, max_length=1000)
    data_entrada: str | None = None
    data_saida: str | None = None
    matricula: str | None = Field(default=None, max_length=45)
    bolsista: bool | None = None
    tipo_bolsa: str | None = Field(default=None, max_length=50)
    horario_atendimento: str | None = Field(default=None, max_length=30)
    suplente: str | None = Field(default=None, max_length=30)
    ferias: str | None = Field(default=None, max_length=150)
    cert_atuacao_DAJ: str | None = Field(default=None, max_length=3)
    inicio_bolsa: str | None = None
    fim_bolsa: str | None = None

    logradouro: str | None = Field(default=None, max_length=100)
    numero: str | None = Field(default=None, max_length=8)
    complemento: str | None = Field(default=None, max_length=100)
    bairro: str | None = Field(default=None, max_length=100)
    cep: str | None = Field(default=None, max_length=9)
    cidade: str | None = Field(default=None, max_length=100)
    estado: str | None = Field(default=None, max_length=100)

    unidade_ids: list[int] | None = None
