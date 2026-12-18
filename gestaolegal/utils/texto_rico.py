"""Descrição em texto rico do caso e da orientação jurídica.

O editor do front grava HTML. O backend é quem garante a segurança:

- `limpar_descricao` roda ao gravar (validadores dos inputs): filtra com `nh3`
  na mesma lista da barra do editor e recusa o que não cabe no MEDIUMTEXT.
- `html_descricao` roda ao ler (modelos `Caso` e `OrientacaoJuridica`): texto
  antigo, em texto simples, vira parágrafos escapados; HTML passa de novo
  pelo filtro. A API só entrega HTML limpo, sem conversão em massa no banco.
- `descricao_em_texto` é a descrição em texto puro: a busca usa (coluna
  `descricao_busca`, ver `descricao_busca` abaixo) e serve onde não cabe formatação
  (notificação, relatórios). Função pública e estável: aceita HTML do editor
  ou texto antigo e devolve sempre o mesmo texto que a busca vê.
"""

import re
from html import escape

import nh3

from gestaolegal.exceptions import ValidationException
from gestaolegal.integrations.djen_html import texto_plano

__all__ = ["descricao_busca", "descricao_em_texto", "html_descricao", "limpar_descricao", "texto_plano", "LIMITE_BYTES"]

# Igual à barra do editor (web/src/lib/components/editor-rico.svelte).
TAGS = frozenset(
    {"p", "br", "strong", "em", "u", "ul", "ol", "li", "h3", "blockquote", "a"}
)
# Teto do MEDIUMTEXT, em bytes: um caractere UTF-8 ocupa de 1 a 4.
LIMITE_BYTES = 16 * 1024 * 1024 - 1
# O editor sempre abre o documento com um bloco; texto antigo não.
_COMECA_COM_BLOCO = re.compile(r"\s*<(p|h3|ul|ol|blockquote)[\s>]", re.IGNORECASE)


def _de_texto_simples(texto: str) -> str:
    linhas = texto.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "".join(f"<p>{escape(linha)}</p>" for linha in linhas)


def html_descricao(texto: str | None) -> str | None:
    if not texto:
        return texto
    if not _COMECA_COM_BLOCO.match(texto):
        texto = _de_texto_simples(texto)
    return nh3.clean(
        texto,
        tags=set(TAGS),
        attributes={"a": {"href"}},
        clean_content_tags={"script", "style", "head", "title"},
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer nofollow",
        set_tag_attribute_values={"a": {"target": "_blank"}},
        strip_comments=True,
    )


def limpar_descricao(texto: str | None) -> str | None:
    if texto is None:
        return None
    limpo = html_descricao(texto) or ""
    if not texto_plano(limpo):
        # Editor vazio ("<p></p>") conta como descrição vazia.
        return ""
    if len(limpo.encode("utf-8")) > LIMITE_BYTES:
        raise ValidationException(
            "A descrição ultrapassa o tamanho máximo de 16 MB. "
            "Reduza o texto ou guarde o conteúdo extra como anexo.",
            field="descricao",
        )
    return limpo


def descricao_em_texto(texto: str | None) -> str:
    """Texto puro da descrição (HTML ou texto antigo): tags fora, entidades decodificadas.

    Cada parágrafo ou item vira uma linha, sem linhas em branco; espaços
    repetidos viram um. Texto antigo sai como foi gravado (linha por linha).
    """
    return "\n".join(linha for linha in texto_plano(html_descricao(texto)).splitlines() if linha)


def descricao_busca(descricao: str | None) -> str | None:
    """Valor da coluna `descricao_busca` (sombra de busca): NULL se a descrição for vazia.

    Gravada pelos repositórios de caso e de orientação (`com_sombra`) e pelo
    seed. Quem gravar `descricao` por SQL fora deles deve preencher a coluna
    com esta função ou rodar `scripts/recalcular_descricao_busca.py`.
    """
    return (descricao_em_texto(descricao) if descricao else "") or None
