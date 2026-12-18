"""Documentos gerados a partir de modelos DOCX do tenant (docxtpl).

O modelo de cada tipo mora no volume privado do tenant
(`<raiz>/<tenant_id>/modelos/<tipo>.docx`), instalado por
`scripts/instalar_modelo.py`. O tipo só aparece se o arquivo existir.

Fluxo: `campos` monta o formulário pré-preenchido com o que o usuário já vê
no dono (caso, processo ou atendido); `gerar` valida os valores enviados,
renderiza em sandbox e anexa o DOCX ao dono pelo `AnexoService`, que confere
o tipo, passa pelo antivírus e grava no volume. O valor editado no formulário
não altera o cadastro. Nos logs vão só o tipo, o dono, o usuário e o sha256
do modelo, nunca os valores.
"""

import io
import logging
import os
import re
from dataclasses import asdict
from datetime import date
from typing import Any

from werkzeug.datastructures import FileStorage

from gestaolegal.database.session import get_session, transaction
from gestaolegal.exceptions import NotFoundException, ValidationException
from gestaolegal.models.arquivo_caso import ArquivoCaso
from gestaolegal.repositories.atendido_repository import AtendidoRepository
from gestaolegal.repositories.caso_repository import CasoRepository
from gestaolegal.repositories.djen_repository import DjenOabRepository
from gestaolegal.repositories.endereco_repository import EnderecoRepository
from gestaolegal.repositories.fila_atendimento_repository import FilaAtendimentoRepository
from gestaolegal.repositories.processo_repository import ProcessoRepository
from gestaolegal.repositories.unidade_repository import UnidadeRepository
from gestaolegal.repositories.user_repository import UserRepository
from gestaolegal.services import private_file_storage
from gestaolegal.services.anexo_politicas import PAPEIS_ANEXAM, POLITICAS_ANEXO
from gestaolegal.services.anexo_service import AnexoService
from gestaolegal.services.documentos import formatacao as fmt
from gestaolegal.services.documentos import render
from gestaolegal.services.documentos.catalogo import (
    CATALOGO, LISTA_MAX, Campo, Contexto, TipoDocumento, variaveis_do_tipo,
)
from gestaolegal.repositories.parte_repository import PartesRepository
from gestaolegal.services.historico_service import HistoricoService
from gestaolegal.utils.cpf import cpf_valido
from gestaolegal.utils.request_context import RequestContext
from gestaolegal.utils.tempo import agora_brasilia, utc_para_brasilia

logger = logging.getLogger(__name__)

CATEGORIA_MODELOS = "modelos"
PAPEIS_GERAM = PAPEIS_ANEXAM
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def ler_modelo(tipo: str) -> bytes | None:
    """Bytes do modelo instalado no tenant ativo, ou None."""
    caminho = private_file_storage.resolve(CATEGORIA_MODELOS, f"{tipo}.docx")
    if not os.path.isfile(caminho):
        return None
    if os.path.getsize(caminho) > render.MODELO_MAX:
        raise ValidationException("O modelo instalado passou do tamanho máximo.", field="modelo")
    with open(caminho, "rb") as arquivo:
        return arquivo.read()


def variaveis_desconhecidas(tipo: TipoDocumento, modelo: bytes) -> set[str]:
    return render.variaveis(modelo) - variaveis_do_tipo(tipo)


def _tipo(tipo: object) -> TipoDocumento:
    if not isinstance(tipo, str) or tipo not in CATALOGO:
        raise NotFoundException(resource="Documento", resource_id=tipo)
    return CATALOGO[tipo]


def _exigir_dono(tipo: TipoDocumento, dono_tipo: str) -> None:
    if dono_tipo not in tipo.donos:
        raise NotFoundException(resource="Documento", resource_id=tipo.tipo)


def _id_opcional(valor: object, campo: str) -> int | None:
    if valor in (None, ""):
        return None
    if isinstance(valor, int) and not isinstance(valor, bool) and valor >= 0:
        return valor
    if isinstance(valor, str) and valor.isascii() and valor.isdigit() and len(valor) <= 10:
        return int(valor)
    raise ValidationException("Identificador inválido", field=campo)


class DocumentoService:
    def __init__(self):
        self.casos = CasoRepository()
        self.atendidos = AtendidoRepository()
        self.processos = ProcessoRepository()
        self.usuarios = UserRepository()

    # Catálogo ---------------------------------------------------------------

    def disponiveis(self) -> list[dict[str, Any]]:
        """Tipos com modelo instalado no tenant ativo."""
        return [
            {"tipo": t.tipo, "titulo": t.titulo, "descricao": t.descricao, "donos": list(t.donos)}
            for t in CATALOGO.values()
            if private_file_storage.exists(CATEGORIA_MODELOS, f"{t.tipo}.docx")
        ]

    def _modelo(self, tipo: TipoDocumento) -> bytes:
        modelo = ler_modelo(tipo.tipo)
        if modelo is None:
            raise NotFoundException(resource="Modelo de documento", resource_id=tipo.tipo)
        return modelo

    # Contexto ---------------------------------------------------------------

    def _visivel(self, dono_tipo: str, dono_id: int):
        politica = POLITICAS_ANEXO[dono_tipo]
        registro = politica.visivel(dono_id, envio=True)
        if registro is None:
            raise NotFoundException(resource=politica.rotulo, resource_id=dono_id)
        return registro

    def _casos_ativos(self, atendido_id: int) -> list:
        """Casos ativos do atendido que quem gera enxerga na unidade."""
        casos = (
            self.casos.find_by_id(i, unidade_id=RequestContext.get_unidades_visiveis())
            for i in self.casos.find_caso_ids_by_atendido_id(atendido_id)
        )
        return [c for c in casos if c and c.status]

    def _contexto(
        self, dono_tipo: str, dono_id: int, atendido_id: int | None, processo_id: int | None
    ) -> tuple[Contexto, dict[str, Any]]:
        """Contexto do render e as escolhas que a tela oferece (outorgante, processo)."""
        info = RequestContext.get_current_user()
        usuario = self.usuarios.find_by_id(info.id)
        if usuario is None:
            raise NotFoundException(resource="Usuário", resource_id=info.id)
        unidade = UnidadeRepository().find_by_id(RequestContext.get_unidade_ativa())
        ctx = Contexto(usuario=usuario, cidade_unidade=(unidade.cidade or "") if unidade else "")
        registro = self._visivel(dono_tipo, dono_id)
        candidatos: list = []
        processos: list = []

        if dono_tipo == "caso":
            ctx.caso = registro
            candidatos = self.atendidos.get_by_ids(self.casos.get_atendido_ids_by_caso_id(dono_id))
            from gestaolegal.services.processo_service import ProcessoService
            processos = self.processos.find_by_caso_id(
                dono_id, unidade_id=RequestContext.get_unidade_ativa(),
                participante_id=ProcessoService._participante(info),
            )
            processos = [p for p in processos if p.status]
            if processo_id is None and len(processos) == 1:
                processo_id = processos[0].id
            if processo_id:
                ctx.processo = next((p for p in processos if p.id == processo_id), None)
                if ctx.processo is None:
                    raise ValidationException("Processo fora deste caso", field="processo")
        elif dono_tipo == "processo":
            ctx.processo = registro
            if registro.id_caso:
                ctx.caso = self.casos.find_by_id(registro.id_caso, unidade_id=RequestContext.get_unidades_visiveis())
            from gestaolegal.services.processo_service import ProcessoService
            ids = [p.id_atendido for p in ProcessoService()._partes(registro, info)
                   if p.id_atendido and p.lado != "adversario" and p.ficha_visivel]
            if ctx.caso:
                ids += self.casos.get_atendido_ids_by_caso_id(ctx.caso.id)
            candidatos = self.atendidos.get_by_ids(list(dict.fromkeys(ids)))
        else:
            candidatos = [registro]
            casos = self._casos_ativos(dono_id)
            # Só sugestão: com um caso só, o número dele vem preenchido.
            ctx.caso = casos[0] if len(casos) == 1 else None

        # Vínculo caso–atendido não garante a mesma unidade: só entra quem tem a ficha na unidade
        # ativa, antes de oferecer o nome, aceitar a escolha ou ler triagem e endereço.
        candidatos = sorted(
            (a for a in candidatos if a.id == dono_id and dono_tipo == "atendido"
             or POLITICAS_ANEXO["atendido"].visivel(a.id, envio=True)),
            key=lambda a: a.nome or "",
        )
        if atendido_id is None and len(candidatos) == 1:
            atendido_id = candidatos[0].id
        if atendido_id:
            ctx.atendido = next((a for a in candidatos if a.id == atendido_id), None)
            if ctx.atendido is None:
                raise ValidationException("Atendido fora deste registro", field="atendido")
            ctx.assistido = self.atendidos.find_assistido_by_atendido_id(atendido_id)
            if ctx.atendido.endereco_id:
                ctx.endereco = EnderecoRepository().find_by_id(ctx.atendido.endereco_id)
            fila = FilaAtendimentoRepository().ultima_do_atendido(atendido_id, RequestContext.get_unidade_ativa())
            if fila:
                ctx.chegada = utc_para_brasilia(fila.data_criacao)
                ctx.saida = utc_para_brasilia(fila.data_saida) if fila.data_saida else None

        if ctx.caso:
            ctx.orientador = self.usuarios.find_by_id(ctx.caso.id_orientador) if ctx.caso.id_orientador else None
            ctx.estagiario = self.usuarios.find_by_id(ctx.caso.id_estagiario) if ctx.caso.id_estagiario else None
        ids_usuarios = [u.id for u in (ctx.usuario, ctx.orientador, ctx.estagiario) if u and u.id]
        ctx.oabs = {
            uid: (uf, fmt.numero_oab(numero))
            for uid, (uf, numero) in DjenOabRepository().por_usuarios(
                ids_usuarios, RequestContext.get_unidade_ativa()).items()
        }

        escolhas = {
            "atendidos": [{"id": a.id, "nome": a.nome} for a in candidatos],
            "atendido_id": ctx.atendido.id if ctx.atendido else None,
            "processos": [{"id": p.id, "numero": p.numero, "identificacao": p.identificacao}
                          for p in processos],
            "processo_id": ctx.processo.id if ctx.processo else None,
        }
        return ctx, escolhas

    @staticmethod
    def _pessoas_com_oab() -> list[dict[str, str]]:
        """Usuários ativos da unidade com OAB: a monitorada no DJEN, senão a do cadastro."""
        unidade = RequestContext.get_unidade_ativa()
        repo = DjenOabRepository()
        pessoas: dict[int, dict[str, str]] = {}
        for u in repo.usuarios_com_oab(unidade, PAPEIS_GERAM):
            uf, numero = fmt.oab(u["oab"])
            if uf:
                pessoas[u["id"]] = {"nome": u["nome"], "uf_oab": uf, "num_oab": numero}
        for o in repo.listar(unidade_id=unidade, so_ativas=True):
            if o.id_usuario and o.usuario_nome:
                pessoas[o.id_usuario] = {"nome": o.usuario_nome, "uf_oab": o.uf_oab,
                                         "num_oab": fmt.numero_oab(o.numero_oab)}
        return sorted(pessoas.values(), key=lambda p: p["nome"])

    # Formulário -------------------------------------------------------------

    def campos(
        self, tipo: object, dono_tipo: str, dono_id: int, atendido: object = None, processo: object = None
    ) -> dict[str, Any]:
        tipo_doc = _tipo(tipo)
        _exigir_dono(tipo_doc, dono_tipo)
        self._modelo(tipo_doc)  # sem modelo instalado, 404 antes de ler o dono
        ctx, escolhas = self._contexto(
            dono_tipo, dono_id, _id_opcional(atendido, "atendido"), _id_opcional(processo, "processo")
        )
        if any(c.tipo == "colaboradores" for c in tipo_doc.campos):
            ctx.pessoas_com_oab = self._pessoas_com_oab()
        campos = []
        for campo in tipo_doc.campos:
            valor = campo.origem(ctx) if campo.origem else None
            if valor in (None, "") and campo.padrao:
                valor = campo.padrao(ctx)
            campos.append({
                "nome": campo.nome,
                "rotulo": campo.rotulo,
                "tipo": campo.tipo,
                "obrigatorio": campo.obrigatorio,
                "grupo": campo.grupo,
                "origem": campo.descricao_origem if campo.origem and valor not in (None, "", []) else "",
                "valor": valor if valor is not None else ([] if campo.tipo in ("lista", "colaboradores") else ""),
                "maximo": campo.maximo,
                "sugestoes": list(campo.sugestoes),
                "ajuda": campo.ajuda,
                **({"opcoes": campo.opcoes(ctx)} if campo.opcoes else {}),
            })
        return {
            "tipo": tipo_doc.tipo,
            "titulo": tipo_doc.titulo,
            "dono": {"tipo": dono_tipo, "id": dono_id},
            **escolhas,
            "campos": campos,
        }

    # Geração ----------------------------------------------------------------

    @staticmethod
    def _texto(campo: Campo, bruto: object) -> str:
        if bruto is None:
            return ""
        if not isinstance(bruto, (str, int)) or isinstance(bruto, bool):
            raise ValidationException(f"{campo.rotulo}: valor inválido", field=campo.nome)
        texto = " ".join(str(bruto).split())
        if len(texto) > campo.maximo:
            raise ValidationException(f"{campo.rotulo}: no máximo {campo.maximo} caracteres", field=campo.nome)
        return texto

    def _valor(self, campo: Campo, bruto: object) -> Any:
        """Valor validado no formato que o modelo recebe."""
        if campo.tipo == "lista":
            itens = bruto if isinstance(bruto, list) else []
            if bruto not in (None, "") and not isinstance(bruto, list) or len(itens) > LISTA_MAX:
                raise ValidationException(f"{campo.rotulo}: até {LISTA_MAX} itens", field=campo.nome)
            valor = [t for t in (self._texto(campo, i) for i in itens) if t]
        elif campo.tipo == "colaboradores":
            itens = bruto if isinstance(bruto, list) else []
            if bruto not in (None, "") and not isinstance(bruto, list) or len(itens) > LISTA_MAX:
                raise ValidationException(f"{campo.rotulo}: até {LISTA_MAX} pessoas", field=campo.nome)
            valor = []
            for item in itens:
                if not isinstance(item, dict):
                    raise ValidationException(f"{campo.rotulo}: item inválido", field=campo.nome)
                nome = self._texto(campo, item.get("nome"))
                uf = self._texto(campo, item.get("uf_oab")).upper()
                if not nome:
                    continue
                if uf and not fmt.uf(uf):
                    raise ValidationException(f"{campo.rotulo}: UF da OAB inválida", field=campo.nome)
                numero = fmt.numero_oab_digitado(self._texto(campo, item.get("num_oab"))[:15])
                valor.append({"nome": nome, "uf_oab": uf, "num_oab": numero, "oab": f"{uf} {numero}".strip()})
        else:
            valor = self._texto(campo, bruto)
            if valor and campo.tipo == "cpf":
                if not cpf_valido(valor):
                    raise ValidationException(f"{campo.rotulo}: CPF inválido", field=campo.nome)
                valor = fmt.cpf(valor)
            elif valor and campo.tipo == "uf":
                valor = fmt.uf(valor)
                if not valor:
                    raise ValidationException(f"{campo.rotulo}: UF inválida", field=campo.nome)
            elif valor and campo.tipo == "data":
                try:
                    valor = fmt.data_extenso(date.fromisoformat(valor))
                except ValueError:
                    raise ValidationException(f"{campo.rotulo}: data inválida", field=campo.nome)
            elif valor and campo.tipo == "hora" and not _HORA.match(valor):
                raise ValidationException(f"{campo.rotulo}: hora inválida (HH:MM)", field=campo.nome)
            elif valor and campo.tipo == "oab":
                valor = fmt.numero_oab_digitado(valor)
            elif valor and campo.tipo == "cnj":
                valor = fmt.cnj(valor)
        if campo.obrigatorio and valor in ("", []):
            raise ValidationException(f"{campo.rotulo}: preenchimento obrigatório", field=campo.nome)
        return valor

    def contexto_do_modelo(self, tipo: TipoDocumento, valores: object) -> dict[str, Any]:
        """Só os campos do catálogo do tipo (minimização), validados."""
        if not isinstance(valores, dict):
            raise ValidationException("Valores do documento ausentes", field="valores")
        contexto: dict[str, Any] = {}
        for campo in tipo.campos:
            valor = self._valor(campo, valores.get(campo.nome))
            contexto.update(campo.expandir(valor) if campo.expandir else {campo.nome: valor})
        return contexto

    def gerar(self, tipo: object, dono_tipo: str, dono_id: int, valores: object) -> dict[str, Any]:
        RequestContext.get_unidade_ativa()  # "Todas as unidades" só consulta: 400 antes de tudo
        tipo_doc = _tipo(tipo)
        _exigir_dono(tipo_doc, dono_tipo)
        modelo = self._modelo(tipo_doc)
        registro = self._visivel(dono_tipo, dono_id)
        desconhecidas = variaveis_desconhecidas(tipo_doc, modelo)
        if desconhecidas:
            raise ValidationException(
                "O modelo instalado pede campos que o sistema não conhece: "
                + ", ".join(sorted(desconhecidas)), field="modelo",
            )
        contexto = self.contexto_do_modelo(tipo_doc, valores)
        sha = render.sha256(modelo)
        conteudo = render.renderizar(modelo, contexto, comentario=f"Modelo {tipo_doc.tipo}, sha256 {sha}")
        nome = f"{tipo_doc.titulo} {agora_brasilia():%Y-%m-%d %Hh%M}.docx"
        arquivo: ArquivoCaso = AnexoService(POLITICAS_ANEXO[dono_tipo]).upload_arquivo(
            dono_id, FileStorage(io.BytesIO(conteudo), filename=nome, content_type=MIME_DOCX)
        )
        user_id = RequestContext.get_current_user().id
        if dono_tipo == "atendido":
            casos = [c.id for c in self._casos_ativos(dono_id)]
            origem = f" pela ficha do atendido #{dono_id}"
        else:
            caso_id = dono_id if dono_tipo == "caso" else getattr(registro, "id_caso", None)
            casos = [caso_id] if caso_id else []
            origem = ""
        logger.info(
            f"Documento {tipo_doc.tipo} gerado: {dono_tipo} {dono_id}, arquivo {arquivo.id}, "
            f"usuário {user_id}, modelo sha256 {sha}"
        )
        try:
            with transaction() as session:
                # Registro de toda geração, com ou sem caso: auditoria_cadastro já guarda quem,
                # quando e o quê por entidade; sem id_parte, não entra no histórico de identidade.
                PartesRepository().auditar(
                    dono_tipo, dono_id, None, "documento", "documento_gerado",
                    depois={"tipo": tipo_doc.tipo, "arquivo_id": arquivo.id, "modelo_sha256": sha},
                )
                for caso_id in casos:
                    HistoricoService().registrar(
                        caso_id, user_id, "documento_gerado",
                        f"Documento gerado{origem}: {tipo_doc.titulo} (modelo {sha[:12]})",
                    )
                # Na requisição, anexo e registro estão nesta mesma sessão, que só confirmaria no
                # teardown: confirmar aqui deixa a falha de commit cair no except abaixo.
                session.commit()
        except Exception:
            # Sem registro, sem anexo: o rollback desfaz a linha do anexo e o arquivo sai do volume.
            get_session().rollback()
            AnexoService(POLITICAS_ANEXO[dono_tipo])._remover_do_volume(
                arquivo.link_arquivo, f"geração de {tipo_doc.tipo} desfeita"
            )
            logger.error(f"Documento {tipo_doc.tipo} desfeito: registro da geração falhou "
                         f"({dono_tipo} {dono_id}, arquivo {arquivo.id})")
            raise
        return {"arquivo": asdict(arquivo), "dono": {"tipo": dono_tipo, "id": dono_id}, "modelo_sha256": sha}
