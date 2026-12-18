"""Processo filho que abre e preenche o modelo DOCX, com limites do sistema.

Roda como script (`python -I filho.py <pasta> <cpu> <memória> <saída> <prazo>
<pid do pai>`), longe do processo da API: um modelo que gaste CPU, memória ou
disco derruba só este filho. Importa apenas a biblioteca padrão, docxtpl,
jinja2 e lxml, e antes de ler a entrada:

- se roda como root (a imagem roda), vira `nobody`: sem acesso ao volume
  privado e com `RLIMIT_NPROC` valendo (root o ignora);
- morre com o pai (`PR_SET_PDEATHSIG`): worker morto por OOM ou kill não deixa
  filho para trás;
- tem prazo de relógio próprio (`alarm`), que não depende do pai estar vivo;
- aplica os limites de CPU, memória, tamanho de arquivo e processos.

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
import signal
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
    resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))  # sem fork (por isso o filho não é root)


NOBODY = 65534


def _rebaixar() -> None:
    if os.geteuid() == 0:
        os.setgroups([])
        os.setgid(NOBODY)
        os.setuid(NOBODY)


def _amarrar_ao_pai(pai: int, prazo: int) -> None:
    import ctypes

    # Depois do setuid: trocar de credencial zera o PDEATHSIG.
    ctypes.CDLL(None, use_errno=True).prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
    if os.getppid() != pai:  # o pai morreu antes do prctl
        os._exit(1)
    signal.alarm(prazo)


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


def _xml_estrito(xml: bytes) -> None:
    """XML bem formado, sem reparo, sem DTD e sem entidade."""
    from lxml import etree

    parser = etree.XMLParser(recover=False, resolve_entities=False, no_network=True, huge_tree=False)
    arvore = etree.fromstring(xml, parser)
    if arvore.getroottree().docinfo.doctype:
        raise ValueError("DTD no XML")


def _classe_modelo():
    from docxtpl import DocxTemplate

    class Modelo(DocxTemplate):
        def render_xml_part(self, src_xml, part, context, jinja_env=None):
            # Confere o XML que sai do template antes do fix_tables, que reabre o corpo com
            # XMLParser(recover=True) e repararia em silêncio o que o template quebrou.
            xml = super().render_xml_part(src_xml, part, context, jinja_env)
            try:
                _xml_estrito(xml.encode("utf-8"))
            except Exception as e:
                raise Erro("xml_invalido", type(e).__name__) from e
            return xml

    return Modelo


def _abrir(modelo: bytes):
    try:
        _xml_confere(modelo)  # o pacote de entrada inteiro, antes de qualquer normalização
        documento = _classe_modelo()(io.BytesIO(modelo))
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
    """Todo XML do pacote abre sem reparo, sem DTD e sem entidade externa."""
    with zipfile.ZipFile(io.BytesIO(conteudo)) as pacote:
        for nome in pacote.namelist():
            if nome.endswith((".xml", ".rels")):
                try:
                    _xml_estrito(pacote.read(nome))
                except Exception as e:
                    raise Erro("xml_invalido", nome) from e


def renderizar(modelo: bytes, contexto: dict, comentario: str = "") -> bytes:
    from jinja2 import TemplateError

    documento = _abrir(modelo)
    try:
        documento.render(contexto, jinja_env=ambiente(), autoescape=True)
    except Erro:
        raise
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
    _rebaixar()
    _amarrar_ao_pai(int(argv[5]), int(argv[4]))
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
