"""Formatos que os modelos esperam: data por extenso, CPF, OAB e CNJ."""

from datetime import date

from gestaolegal.services.djen_service import UFS, separar_oab
from gestaolegal.utils.cnj import mascarar_cnj, normalizar_cnj
from gestaolegal.utils.cpf import so_digitos

MESES = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
    "agosto", "setembro", "outubro", "novembro", "dezembro",
)


def data_extenso(dia: date) -> str:
    """18 de dezembro de 2026 (o que o docassemble imprimia)."""
    return f"{dia.day} de {MESES[dia.month - 1]} de {dia.year}"


def cpf(valor: str | None) -> str:
    digitos = so_digitos(valor or "")
    if len(digitos) != 11:
        return (valor or "").strip()
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"


def numero_oab(digitos: str | None) -> str:
    """123456 -> 123.456 (máscara dos modelos); o resto passa como veio."""
    if not digitos or not digitos.isdigit():
        return digitos or ""
    return f"{int(digitos):,}".replace(",", ".")


def numero_oab_digitado(texto: str) -> str:
    """Número digitado na tela: só dígitos (com ponto ou espaço) ganha a máscara; o resto, como veio."""
    if texto and all(c.isdigit() or c in ". " for c in texto):
        return numero_oab(so_digitos(texto))
    return texto


def oab(valor: str | None) -> tuple[str, str]:
    """(UF, número formatado) de um `usuarios.oab` em texto livre; senão vazio."""
    separada = separar_oab(valor)
    if not separada:
        return "", ""
    digitos, uf = separada
    return uf, numero_oab(digitos)


def uf(valor: str | None) -> str:
    """Sigla de UF, só se o valor já for uma; endereço com nome por extenso não vira sugestão."""
    sigla = (valor or "").strip().upper()
    return sigla if sigla in UFS else ""


def cnj(valor: str | None) -> str:
    digitos = normalizar_cnj(valor)
    return mascarar_cnj(digitos) if digitos else (valor or "").strip()
