"""Instala o modelo DOCX de um tipo de documento no volume privado de um tenant.

    uv run python scripts/instalar_modelo.py --tenant SLUG --tipo procuracao modelo.docx
    uv run python scripts/instalar_modelo.py --tenant SLUG --tipo procuracao modelo.docx --so-validar

Executar no contêiner da API (precisa do volume `PRIVATE_FILES_ROOT` e do
ClamAV). Antes de copiar, o arquivo passa pelas mesmas checagens de um anexo
(extensão, estrutura do DOCX, sem macro, antivírus), as variáveis do modelo
são conferidas contra o catálogo do tipo e o modelo é preenchido uma vez com
dados de exemplo, no mesmo sandbox da geração. O destino é
`<raiz>/<tenant_id>/modelos/<tipo>.docx`; a versão anterior, se diferente,
fica ao lado como `<tipo>.<sha256 curto>.anterior.docx`. Imprime o sha256.

Grava no volume do ambiente em que roda: em produção, é passo de deploy.
"""

import argparse
import io
import os
import shutil
import sys
import uuid
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from werkzeug.datastructures import FileStorage

from gestaolegal.exceptions import GestaoLegalException
from gestaolegal.services import private_file_storage
from gestaolegal.services.anexo_service import AnexoService
from gestaolegal.services.documento_service import (
    CATEGORIA_MODELOS, MIME_DOCX, ler_modelo, variaveis_desconhecidas,
)
from gestaolegal.services.documentos import render
from gestaolegal.services.documentos.catalogo import CATALOGO, TipoDocumento
from gestaolegal.utils.request_context import contexto_tenant


class ModeloInvalido(Exception):
    pass


def _exemplo(tipo: TipoDocumento) -> dict:
    contexto: dict = {}
    for campo in tipo.campos:
        valor = {
            "lista": ["Documento de exemplo"],
            "colaboradores": [{"nome": "Pessoa de exemplo", "uf_oab": "MG", "num_oab": "1"}],
        }.get(campo.tipo, "Exemplo")
        contexto.update(campo.expandir(valor) if campo.expandir else {campo.nome: valor})
    return contexto


def validar(tipo: str, conteudo: bytes, nome_arquivo: str) -> TipoDocumento:
    """Confere o arquivo; levanta `ModeloInvalido` com a explicação."""
    if tipo not in CATALOGO:
        raise ModeloInvalido(f"Tipo desconhecido: {tipo}. Tipos: {', '.join(sorted(CATALOGO))}")
    tipo_doc = CATALOGO[tipo]
    if not nome_arquivo.lower().endswith(".docx"):
        raise ModeloInvalido("O modelo precisa ser um arquivo .docx")
    try:
        AnexoService._validar_anexo(
            FileStorage(io.BytesIO(conteudo), filename=nome_arquivo, content_type=MIME_DOCX),
            dono="modelo", operacao="instalacao",
        )
        desconhecidas = variaveis_desconhecidas(tipo_doc, conteudo)
        if desconhecidas:
            raise ModeloInvalido(
                "O modelo pede variáveis que o catálogo do tipo não tem: " + ", ".join(sorted(desconhecidas))
            )
        render.renderizar(conteudo, _exemplo(tipo_doc))
    except GestaoLegalException as e:
        raise ModeloInvalido(e.message) from e
    return tipo_doc


def instalar(tenant_id: int, tipo: str, caminho: str, *, so_validar: bool = False) -> str:
    """Valida e copia o modelo para o tenant. Devolve o sha256 instalado."""
    if os.path.getsize(caminho) > render.MODELO_MAX:
        raise ModeloInvalido(f"O modelo passa de {render.MODELO_MAX // (1024 * 1024)} MiB")
    with open(caminho, "rb") as arquivo:
        conteudo = arquivo.read()
    with contexto_tenant(tenant_id):
        validar(tipo, conteudo, os.path.basename(caminho))
        sha = render.sha256(conteudo)
        if so_validar:
            return sha
        destino = private_file_storage.resolve(CATEGORIA_MODELOS, f"{tipo}.docx")
        anterior = ler_modelo(tipo)
        if anterior is not None and anterior != conteudo:
            copia = private_file_storage.resolve(
                CATEGORIA_MODELOS, f"{tipo}.{render.sha256(anterior)[:12]}.anterior.docx"
            )
            shutil.copyfile(destino, copia)
        temporario = os.path.join(os.path.dirname(destino), f".tmp_{uuid.uuid4().hex}")
        try:
            with open(temporario, "wb") as saida:
                saida.write(conteudo)
            os.chmod(temporario, 0o640)
            os.replace(temporario, destino)
        finally:
            if os.path.exists(temporario):
                os.remove(temporario)
    return sha


def _tenant_id(slug: str) -> int:
    from sqlalchemy import select

    from gestaolegal.database.session import get_session
    from gestaolegal.database.tables import tenants
    from gestaolegal.utils.request_context import sem_tenant

    with sem_tenant("instalação de modelo de documento: achar o tenant pelo slug"):
        session = get_session()
        try:
            tenant_id = session.execute(select(tenants.c.id).where(tenants.c.slug == slug)).scalar_one_or_none()
        finally:
            session.close()
    if tenant_id is None:
        raise ModeloInvalido(f"Tenant não encontrado: {slug}")
    return tenant_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--tenant", required=True, help="slug do tenant (ex.: npj-demo)")
    parser.add_argument("--tipo", required=True, choices=sorted(CATALOGO))
    parser.add_argument("--so-validar", action="store_true", help="confere o arquivo sem instalar")
    parser.add_argument("arquivo")
    args = parser.parse_args(argv)

    from gestaolegal import create_app

    app = create_app()
    with app.app_context():
        try:
            sha = instalar(_tenant_id(args.tenant), args.tipo, args.arquivo, so_validar=args.so_validar)
        except ModeloInvalido as e:
            print(f"Modelo recusado: {e}", file=sys.stderr)
            return 1
    acao = "Modelo válido (não instalado)" if args.so_validar else "Modelo instalado"
    print(f"{acao}: {args.tenant}/{args.tipo} sha256 {sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
