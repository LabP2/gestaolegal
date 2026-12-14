"""Validação de CPF e CNPJ (dígitos verificadores)."""
import re


def so_digitos(valor: str) -> str:
    return re.sub(r"\D", "", valor)


def cpf_valido(valor: str) -> bool:
    if not re.fullmatch(r"[0-9.\- ]+", valor):
        return False
    digits = re.sub(r"\D", "", valor)
    if len(digits) != 11 or len(set(digits)) == 1:
        return False
    for size in (9, 10):
        digit = (sum(int(digits[i]) * (size + 1 - i) for i in range(size)) * 10 % 11) % 10
        if digit != int(digits[size]):
            return False
    return True


def cnpj_valido(valor: str) -> bool:
    if not re.fullmatch(r"[0-9.\-/ ]+", valor):
        return False
    digits = re.sub(r"\D", "", valor)
    if len(digits) != 14 or len(set(digits)) == 1:
        return False
    for size in (12, 13):
        pesos = [(size - 1 - i) % 8 + 2 for i in range(size)]
        resto = sum(int(digits[i]) * pesos[i] for i in range(size)) % 11
        if (0 if resto < 2 else 11 - resto) != int(digits[size]):
            return False
    return True
