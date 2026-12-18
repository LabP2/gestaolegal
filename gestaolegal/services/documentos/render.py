"""Render dos modelos DOCX com docxtpl, em processo filho, sandbox e autoescape.

- Sem `autoescape`, um nome como "Fulana & <Cia>" corrompe o XML do DOCX:
  o `&` some e `<Cia>` entra cru. A política da linguagem (filtros e globais
  mínimos, sem `safe` nem `{% autoescape false %}`) está em `filho.py`.
- Sem sandbox, um modelo executaria Python (`''.__class__.__mro__...`).
- O sandbox não limita tempo, memória nem tamanho da saída: abrir e preencher
  rodam num processo filho com prazo, `RLIMIT_CPU`, `RLIMIT_AS` e
  `RLIMIT_FSIZE`, e no máximo `SIMULTANEOS` filhos por processo da API.

Função única de propósito: trocar o motor (docassemble, por exemplo) é
trocar `renderizar`, sem mexer em catálogo, telas, anexo ou histórico.
"""

import base64
import hashlib
import glob
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

from gestaolegal.exceptions import ValidationException

FILHO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "filho.py")
MODELO_MAX = 10 * 1024 * 1024  # bytes do DOCX do modelo
PRAZO = 20  # segundos de relógio por filho
CPU = 15  # segundos de CPU
MEMORIA = 1024 * 1024 * 1024  # espaço de endereçamento do filho
SAIDA_MAX = 50 * 1024 * 1024  # bytes do DOCX gerado
SIMULTANEOS = 2
_vagas = threading.BoundedSemaphore(SIMULTANEOS)
PREFIXO = "gl-modelo-"
FAXINA_INTERVALO = 60  # segundos entre faxinas no mesmo processo
_ultima_faxina: float | None = None


def limpar_temporarios(idade: float = 600, raiz: str | None = None) -> int:
    """Apaga pastas de filhos com mais de `idade` segundos, deixadas por um worker morto."""
    limite = time.time() - idade
    apagadas = 0
    for pasta in glob.glob(os.path.join(raiz or tempfile.gettempdir(), f"{PREFIXO}*")):
        try:
            if os.path.getmtime(pasta) < limite:
                shutil.rmtree(pasta)
                apagadas += 1
        except OSError:
            pass
    return apagadas

_MENSAGENS = {
    "docx_invalido": "O modelo não é um DOCX válido.",
    "xml_invalido": "O modelo gerou um documento com XML inválido.",
    "memoria": "O modelo passou do limite de memória ao ser preenchido.",
    "saida": "O documento gerado passou do tamanho máximo.",
}


def _erro(tipo: str, detalhe: str = "") -> ValidationException:
    if tipo == "sintaxe":
        return ValidationException(f"O modelo tem erro de sintaxe: {detalhe}", field="modelo")
    if tipo == "tempo":
        return ValidationException(f"O modelo passou do limite de tempo ao ser preenchido ({PRAZO} s).",
                                   field="modelo")
    if tipo == "preenchimento":
        return ValidationException(f"O modelo não pôde ser preenchido: {detalhe}", field="modelo")
    return ValidationException(_MENSAGENS.get(tipo, "O modelo não pôde ser preenchido."), field="modelo")


def _no_filho(pedido: dict, arquivo_saida: str) -> bytes:
    if len(pedido["modelo"]) > MODELO_MAX:
        raise ValidationException("O modelo passou do tamanho máximo.", field="modelo")
    entrada = json.dumps({**pedido, "modelo": base64.b64encode(pedido["modelo"]).decode()}).encode()
    global _ultima_faxina
    # Na primeira geração e depois no máximo uma vez por intervalo: sobra recente demais numa
    # faxina sai numa seguinte. Os 600 s de idade poupam pastas em uso (o filho morre em ~22 s).
    agora = time.monotonic()
    if _ultima_faxina is None or agora - _ultima_faxina >= FAXINA_INTERVALO:
        _ultima_faxina = agora
        limpar_temporarios()
    if not _vagas.acquire(timeout=PRAZO):
        raise ValidationException("Muitos documentos sendo gerados agora; tente de novo em instantes.",
                                  field="modelo")
    try:
        with tempfile.TemporaryDirectory(prefix=PREFIXO) as pasta:
            if os.geteuid() == 0:  # o filho vira nobody e grava só aqui
                os.chown(pasta, 65534, 65534)
            # Prazo próprio do filho, um pouco depois do nosso: vale mesmo se este processo morrer.
            prazo_filho = math.ceil(PRAZO) + 2
            try:
                fim = subprocess.run(
                    [sys.executable, "-I", FILHO, pasta, str(CPU), str(MEMORIA), str(SAIDA_MAX),
                     str(prazo_filho), str(os.getpid())],
                    input=entrada, capture_output=True, timeout=PRAZO, env={"PATH": os.defpath},
                )
            except subprocess.TimeoutExpired:  # run() já matou e recolheu o filho
                raise _erro("tempo")
            caminho_erro = os.path.join(pasta, "erro.json")
            if os.path.exists(caminho_erro):
                with open(caminho_erro) as f:
                    erro = json.load(f)
                raise _erro(str(erro.get("tipo")), str(erro.get("detalhe", ""))[:300])
            if fim.returncode in (-signal.SIGXCPU, -signal.SIGALRM):
                raise _erro("tempo")
            caminho = os.path.join(pasta, arquivo_saida)
            if fim.returncode != 0 or not os.path.exists(caminho):
                raise _erro("falha")
            with open(caminho, "rb") as f:
                return f.read()
    finally:
        _vagas.release()


def variaveis(modelo: bytes) -> set[str]:
    """Variáveis que o modelo pede (as não declaradas dentro dele)."""
    return set(json.loads(_no_filho({"op": "variaveis", "modelo": modelo}, "variaveis.json")))


def renderizar(modelo: bytes, contexto: dict, *, comentario: str = "") -> bytes:
    """DOCX preenchido. `comentario` vai nas propriedades do arquivo."""
    pedido = {"op": "renderizar", "modelo": modelo, "contexto": contexto, "comentario": comentario}
    return _no_filho(pedido, "saida.docx")


def sha256(modelo: bytes) -> str:
    return hashlib.sha256(modelo).hexdigest()
