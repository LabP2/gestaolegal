"""Render dos modelos DOCX com docxtpl, sempre em sandbox e com autoescape.

- Sem `autoescape`, um nome como "Fulana & <Cia>" corrompe o XML do DOCX:
  o `&` some e `<Cia>` entra cru.
- Sem sandbox, um modelo enviado por tenant executaria Python
  (`''.__class__.__mro__...`). O `SandboxedEnvironment` barra com
  `SecurityError` e limita `range` a 100 mil itens.

Função única de propósito: trocar o motor (docassemble, por exemplo) é
trocar `renderizar`, sem mexer em catálogo, telas, anexo ou histórico.
"""

import hashlib
import io

from docxtpl import DocxTemplate
from jinja2 import TemplateError
from jinja2.sandbox import SandboxedEnvironment

from gestaolegal.exceptions import ValidationException


def _ambiente() -> SandboxedEnvironment:
    return SandboxedEnvironment(autoescape=True)


def _abrir(modelo: bytes) -> DocxTemplate:
    try:
        return DocxTemplate(io.BytesIO(modelo))
    except Exception as e:  # zip ou XML inválido
        raise ValidationException("O modelo não é um DOCX válido.", field="modelo") from e


def variaveis(modelo: bytes) -> set[str]:
    """Variáveis que o modelo pede (as não declaradas dentro dele)."""
    try:
        return set(_abrir(modelo).get_undeclared_template_variables(_ambiente()))
    except TemplateError as e:
        raise ValidationException(f"O modelo tem erro de sintaxe: {e}", field="modelo") from e


def renderizar(modelo: bytes, contexto: dict, *, comentario: str = "") -> bytes:
    """DOCX preenchido. `comentario` vai nas propriedades do arquivo."""
    documento = _abrir(modelo)
    try:
        documento.render(contexto, jinja_env=_ambiente(), autoescape=True)
    except (TemplateError, ArithmeticError, LookupError, TypeError, ValueError) as e:
        # SecurityError do sandbox, range grande demais, conta impossível...
        raise ValidationException(f"O modelo não pôde ser preenchido: {e}", field="modelo") from e
    if comentario:
        documento.docx.core_properties.comments = comentario
    saida = io.BytesIO()
    documento.save(saida)
    return saida.getvalue()


def sha256(modelo: bytes) -> str:
    return hashlib.sha256(modelo).hexdigest()
