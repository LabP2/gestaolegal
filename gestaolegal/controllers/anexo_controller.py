"""Registra o contrato de arquivos e pastas para um dono."""
from dataclasses import asdict
from flask import request, send_file
from gestaolegal.exceptions import ValidationException
from gestaolegal.services import private_file_storage
from gestaolegal.utils.api_decorators import authenticated, authorized
from gestaolegal.utils.api_response import success_response


def registrar_rotas_anexos(blueprint, politica, service_factory):
    @blueprint.route("/<int:dono_id>/arquivos", methods=["GET"])
    @authenticated
    def get_arquivos_by_caso(dono_id: int):
        caso_service = service_factory()
        arquivos = caso_service.listar(dono_id)

        return success_response(
            data={"arquivos": [asdict(arquivo) for arquivo in arquivos]}
        )


    @blueprint.route("/<int:dono_id>/arquivos", methods=["POST"])
    @authorized(*politica.papeis_anexam)
    def upload_arquivo_caso(dono_id: int):
        caso_service = service_factory()

        if "arquivo" not in request.files:
            raise ValidationException("Nenhum arquivo enviado", field="arquivo")

        file = request.files["arquivo"]
        bruto = (request.form.get("id_pasta") or "").strip()
        if bruto and not (bruto.isascii() and bruto.isdigit() and len(bruto) <= 10):
            raise ValidationException("Pasta inválida", field="id_pasta")
        arquivo = caso_service.upload_arquivo(dono_id, file, int(bruto) if bruto else None)

        return success_response(
            data=asdict(arquivo),
            message="Arquivo carregado com sucesso",
            status_code=201,
        )


    @blueprint.route(
        "/<int:dono_id>/arquivos/<int:arquivo_id>/download", methods=["GET"]
    )
    @authenticated
    def download_arquivo_caso(dono_id: int, arquivo_id: int):
        caso_service = service_factory()
        filepath, nome = caso_service.get_arquivo_for_download(arquivo_id, dono_id)

        return private_file_storage.aplicar_headers_download(
            send_file(filepath, as_attachment=True, download_name=nome)
        )


    @blueprint.route("/<int:dono_id>/arquivos/<int:arquivo_id>", methods=["PUT"])
    @(authenticated if politica.autor_pode_excluir else authorized(*politica.papeis_gerem))
    def replace_arquivo_caso(dono_id: int, arquivo_id: int):
        caso_service = service_factory()

        if "arquivo" not in request.files:
            raise ValidationException("Nenhum arquivo enviado", field="arquivo")

        arquivo = caso_service.replace_arquivo(arquivo_id, dono_id, request.files["arquivo"])

        return success_response(data=asdict(arquivo), message="Arquivo substituído com sucesso")


    @blueprint.route("/<int:dono_id>/arquivos/<int:arquivo_id>", methods=["PATCH"])
    @authenticated
    def rename_arquivo_caso(dono_id: int, arquivo_id: int):
        corpo = request.get_json(silent=True) or {}
        # `id_pasta` move (nulo = raiz); `nome` renomeia. A tela manda um por vez.
        if "id_pasta" in corpo and "nome" not in corpo:
            arquivo = service_factory().mover_arquivo(arquivo_id, dono_id, corpo["id_pasta"])
            return success_response(data=asdict(arquivo), message="Arquivo movido com sucesso")
        arquivo = service_factory().rename_arquivo(arquivo_id, dono_id, corpo.get("nome"))
        return success_response(data=asdict(arquivo), message="Arquivo renomeado com sucesso")


    @blueprint.route("/<int:dono_id>/pastas", methods=["GET"])
    @authenticated
    def get_pastas_caso(dono_id: int):
        pastas = service_factory().pastas(dono_id)
        return success_response(data={"pastas": [asdict(p) for p in pastas]})


    @blueprint.route("/<int:dono_id>/pastas", methods=["POST"])
    @authorized(*politica.papeis_anexam)
    def create_pasta_caso(dono_id: int):
        corpo = request.get_json(silent=True) or {}
        pasta = service_factory().criar_pasta(dono_id, corpo.get("nome"), corpo.get("id_pasta_pai"))
        return success_response(data=asdict(pasta), message="Pasta criada", status_code=201)


    @blueprint.route("/<int:dono_id>/pastas/<int:pasta_id>", methods=["PATCH"])
    @authorized(*politica.papeis_gerem)
    def rename_pasta_caso(dono_id: int, pasta_id: int):
        corpo = request.get_json(silent=True) or {}
        if "id_pasta_pai" in corpo and "nome" not in corpo:
            pasta = service_factory().mover_pasta(pasta_id, dono_id, corpo["id_pasta_pai"])
            return success_response(data=asdict(pasta), message="Pasta movida")
        pasta = service_factory().renomear_pasta(pasta_id, dono_id, corpo.get("nome"))
        return success_response(data=asdict(pasta), message="Pasta renomeada")


    @blueprint.route("/<int:dono_id>/pastas/<int:pasta_id>", methods=["DELETE"])
    @authorized(*politica.papeis_gerem)
    def delete_pasta_caso(dono_id: int, pasta_id: int):
        service_factory().excluir_pasta(pasta_id, dono_id)
        return success_response(message="Pasta excluída")


    @blueprint.route("/<int:dono_id>/arquivos/zip", methods=["GET"])
    @authenticated
    def zip_arquivos_caso(dono_id: int):
        bruto = request.args.get("ids")
        ids = None
        if bruto is not None:
            partes = [p.strip() for p in bruto.split(",") if p.strip()]
            if not partes or not all(p.isascii() and p.isdigit() and len(p) <= 10 for p in partes):
                raise ValidationException("Lista de arquivos inválida", field="ids")
            ids = [int(p) for p in partes]
        zip_file = service_factory().montar_zip(dono_id, ids)
        return private_file_storage.aplicar_headers_download(
            send_file(
                zip_file,
                mimetype="application/zip",
                as_attachment=True,
                download_name=f"{politica.coluna.removeprefix('id_')}-{dono_id}-arquivos.zip",
            )
        )


    @blueprint.route("/<int:dono_id>/arquivos/<int:arquivo_id>", methods=["DELETE"])
    @(authenticated if politica.autor_pode_excluir else authorized(*politica.papeis_gerem))
    def delete_arquivo_caso(dono_id: int, arquivo_id: int):
        caso_service = service_factory()
        caso_service.delete_arquivo(arquivo_id, dono_id)

        return success_response(message="Arquivo removido com sucesso")
