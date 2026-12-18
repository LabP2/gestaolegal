"""Processo filho que abre e preenche o modelo DOCX, com limites do sistema.

Roda como script (`python -I filho.py <pasta> <cpu> <memória> <saída>`), longe
do processo da API: um modelo que gaste CPU, memória ou disco derruba só este
filho. Importa apenas a biblioteca padrão, docxtpl, jinja2 e lxml, e aplica os
limites antes de ler a entrada.

Entrada (stdin, JSON): `op` ("variaveis" ou "renderizar"), `modelo` (base64),
`contexto` e `comentario`. Saída em `<pasta>`: `saida.docx` ou
`variaveis.json`; em erro conhecido, `erro.json` com `tipo` e `detalhe`, e
código 2.

Política da linguagem dos modelos (além do sandbox): autoescape ligado e sem
como desligar. Filtros só os de `FILTROS`, global só `range` (limitado pelo
sandbox), e `{% autoescape %}` recusado. `safe`, `tojson`, `xmlattr` e
similares devolvem `Markup` e furariam o escape: ficam de fora.
"""

import base64
import errno
import io
import json
import os
import resource
import sys
import zipfile

FILTROS = frozenset({
    "capitalize", "count", "d", "default", "e", "escape", "first", "int", "join", "last",
    "length", "lower", "replace", "string", "title", "trim", "upper",
})


def _limitar(cpu: int, memoria: int, saida: int) -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
    resource.setrlimit(resource.RLIMIT_AS, (memoria, memoria))
    resource.setrlimit(resource.RLIMIT_FSIZE, (saida, saida))
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))  # sem fork (não vale para root)


def ambiente():
    from jinja2 import TemplateSyntaxError, nodes
    from jinja2.sandbox import SandboxedEnvironment

    class Ambiente(SandboxedEnvironment):
        def __init__(self):
            super().__init__(autoescape=True)
            self.filters = {nome: f for nome, f in self.filters.items() if nome in FILTROS}
            self.globals = {"range": self.globals["range"]}

        def _parse(self, source, name, filename):
            arvore = super()._parse(source, name, filename)
            for no in arvore.find_all((nodes.EvalContextModifier, nodes.MarkSafe, nodes.MarkSafeIfAutoescape)):
                raise TemplateSyntaxError("autoescape não pode ser desligado no modelo", no.lineno, name, filename)
            return arvore

    return Ambiente()


class Erro(Exception):
    def __init__(self, tipo: str, detalhe: str = ""):
        super().__init__(tipo)
        self.tipo, self.detalhe = tipo, detalhe[:300]


def _abrir(modelo: bytes):
    from docxtpl import DocxTemplate

    try:
        documento = DocxTemplate(io.BytesIO(modelo))
        documento.init_docx()  # o construtor é preguiçoso: abrir de fato aqui
        return documento
    except Exception as e:  # zip, XML ou pacote OOXML incompleto
        raise Erro("docx_invalido", type(e).__name__) from e


def variaveis(modelo: bytes) -> list[str]:
    from jinja2 import TemplateError

    documento = _abrir(modelo)
    try:
        return sorted(documento.get_undeclared_template_variables(ambiente()))
    except TemplateError as e:
        raise Erro("sintaxe", str(e)) from e
    except Exception as e:
        raise Erro("docx_invalido", type(e).__name__) from e


def _xml_confere(conteudo: bytes) -> None:
    """Todo XML do DOCX final abre sem reparo, sem DTD e sem entidade externa."""
    from lxml import etree

    parser = etree.XMLParser(recover=False, resolve_entities=False, no_network=True, huge_tree=False)
    with zipfile.ZipFile(io.BytesIO(conteudo)) as pacote:
        for nome in pacote.namelist():
            if nome.endswith((".xml", ".rels")):
                arvore = etree.fromstring(pacote.read(nome), parser)
                if arvore.getroottree().docinfo.doctype:
                    raise Erro("xml_invalido", nome)


def renderizar(modelo: bytes, contexto: dict, comentario: str = "") -> bytes:
    from jinja2 import TemplateError

    documento = _abrir(modelo)
    try:
        documento.render(contexto, jinja_env=ambiente(), autoescape=True)
    except TemplateError as e:
        raise Erro("preenchimento", str(e)) from e
    except (ArithmeticError, LookupError, TypeError, ValueError) as e:
        raise Erro("preenchimento", f"{type(e).__name__}: {e}") from e
    except MemoryError:
        raise
    except Exception as e:
        raise Erro("docx_invalido", type(e).__name__) from e
    if comentario:
        documento.docx.core_properties.comments = comentario
    saida = io.BytesIO()
    documento.save(saida)
    conteudo = saida.getvalue()
    try:
        _xml_confere(conteudo)
    except Erro:
        raise
    except Exception as e:
        raise Erro("xml_invalido", type(e).__name__) from e
    return conteudo


def main(argv: list[str]) -> int:
    pasta, cpu, memoria, limite_saida = argv[0], int(argv[1]), int(argv[2]), int(argv[3])
    _limitar(cpu, memoria, limite_saida)
    try:
        pedido = json.load(sys.stdin)
        modelo = base64.b64decode(pedido["modelo"])
        if pedido["op"] == "variaveis":
            with open(os.path.join(pasta, "variaveis.json"), "w") as f:
                json.dump(variaveis(modelo), f)
        else:
            conteudo = renderizar(modelo, pedido["contexto"], pedido.get("comentario", ""))
            with open(os.path.join(pasta, "saida.docx"), "wb") as f:
                f.write(conteudo)
        return 0
    except Erro as e:
        tipo, detalhe = e.tipo, e.detalhe
    except MemoryError:
        tipo, detalhe = "memoria", ""
    except OSError as e:
        if e.errno != errno.EFBIG:  # o Python ignora SIGXFSZ: a escrita além do limite falha assim
            raise
        tipo, detalhe = "saida", ""
    with open(os.path.join(pasta, "erro.json"), "w") as f:
        json.dump({"tipo": tipo, "detalhe": detalhe}, f)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
