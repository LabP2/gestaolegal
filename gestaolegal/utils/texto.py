import unicodedata


def normalizar_chave(texto: str | None) -> str:
    """Forma de comparação: sem acento, sem caixa, espaços colapsados.

    "  Ação  Trabalhista" e "acao trabalhista" dão a mesma chave.
    """
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(c)
    )
    return " ".join(sem_acento.casefold().split())
