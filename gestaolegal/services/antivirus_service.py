"""Gate obrigatório e status informativo; nunca libera por falha de serviço."""
import fcntl
import json
import logging
import os
import tempfile
import threading
import time
import uuid
import zipfile
from contextlib import contextmanager
from datetime import datetime, timezone

from flask import current_app, g, has_request_context

from gestaolegal.exceptions import AntivirusException
from gestaolegal.services.clamav_client import ClamAVClient, ClamAVUnavailable, ScanResult
from gestaolegal.utils.request_context import RequestContext

security_logger = logging.getLogger("upload_security")
status_lock = threading.Lock()


def cliente(timeout=None):
    config = current_app.config
    return ClamAVClient(host=config.get("CLAMAV_HOST", "clamd"),
                        port=config.get("CLAMAV_PORT", 3310),
                        timeout=timeout or config.get("CLAMAV_TIMEOUT", 120),
                        timezone=config.get("CLAMAV_TIMEZONE", "UTC"))


def status():
    # Cache por aplicação/processo; falhas substituem o sucesso expirado.
    with status_lock:
        cached = current_app.extensions.get("antivirus_status")
        if cached and time.monotonic() < cached[0]:
            return dict(cached[1])
        try:
            result = cliente(timeout=2).version()
            age = datetime.now(timezone.utc) - datetime.fromisoformat(result["atualizado_em"])
            result["desatualizado"] = age.total_seconds() > 86400
            if result["desatualizado"]:
                security_logger.warning(json.dumps({"event": "antivirus_signatures_stale",
                                                    "engine": result["engine"], "base": result["base"],
                                                    "atualizado_em": result["atualizado_em"]}))
            ttl = 60
        except ClamAVUnavailable:
            result = {"disponivel": False, "engine": None, "base": None,
                      "atualizado_em": None, "desatualizado": False}
            ttl = 10
        current_app.extensions["antivirus_status"] = (time.monotonic() + ttl, result)
        return dict(result)


@contextmanager
def vaga_scan():
    # flock compartilha duas vagas entre TODOS os workers da API no contêiner.
    # Não aguardar fila aqui: preservar workers para consultas (4 no Gunicorn).
    directory = os.path.join(tempfile.gettempdir(), "gestaolegal-antivirus")
    os.makedirs(directory, mode=0o700, exist_ok=True)
    slot = None
    try:
        for index in range(2):
            candidate = open(os.path.join(directory, str(index)), "a")
            try:
                fcntl.flock(candidate, fcntl.LOCK_EX | fcntl.LOCK_NB)
                slot = candidate
                break
            except BlockingIOError:
                candidate.close()
        if slot is None:
            raise ClamAVUnavailable("capacidade esgotada")
        yield
    finally:
        if slot is not None:
            slot.close()


def _zip_nao_verificavel(stream):
    # clamd 1.5.5 pode omitir membro ZIP maior que MaxFileSize sem FOUND,
    # mesmo com AlertExceedsMax. Conferir antes de aceitar o OK do daemon;
    # vale também para ZIPs com prefixo (por exemplo, um PDF políglota).
    try:
        if not zipfile.is_zipfile(stream):
            return False
        with zipfile.ZipFile(stream) as archive:
            entries = archive.infolist()
            return (len(entries) > 10000
                    or sum(entry.file_size for entry in entries) > 400 * 1024 * 1024
                    or any(entry.file_size > 100 * 1024 * 1024 or entry.flag_bits & 1
                           for entry in entries))
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise ClamAVUnavailable("inspeção ZIP indisponível") from exc
    finally:
        stream.seek(0)


def verificar_stream(stream, tamanho, *, dono="arquivo", operacao="envio", registro_id=None):
    started = time.monotonic()
    resultado, assinatura = "indisponivel", ""
    info = {"engine": None, "base": None}
    try:
        with vaga_scan():
            info = status()
            scan = (ScanResult("inconclusivo") if _zip_nao_verificavel(stream)
                    else cliente().scan(stream, tamanho))
            resultado, assinatura = scan.resultado, scan.assinatura
    except (ClamAVUnavailable, OSError):
        resultado = "indisponivel"
    finally:
        try:
            stream.seek(0)
        except (OSError, ValueError):
            resultado = "indisponivel"
        try:
            user_id = RequestContext.get_current_user().id
        except RuntimeError:
            user_id = None
        correlation = str(uuid.uuid4())
        if has_request_context():
            if not getattr(g, "security_request_id", None):
                g.security_request_id = correlation
            correlation = g.security_request_id
        code = AntivirusException.CODIGOS.get(resultado)
        security_logger.info(json.dumps({
            "event": "upload_security_result", "timestamp": datetime.now(timezone.utc).isoformat(),
            "request_id": correlation, "resultado": resultado, "codigo": code,
            "duracao_ms": round((time.monotonic() - started) * 1000), "bytes": tamanho,
            "engine": info.get("engine"), "base": info.get("base"),
            "dono": dono, "operacao": operacao, "registro_id": registro_id,
            "tenant_id": RequestContext.get_tenant_ou_none(), "user_id": user_id,
            "assinatura": "".join(c for c in assinatura if 32 <= ord(c) <= 126)[:256],
        }))
    if resultado != "limpo":
        raise AntivirusException(resultado, substituicao=operacao == "substituicao")
