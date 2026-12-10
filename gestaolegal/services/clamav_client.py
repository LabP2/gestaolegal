"""Cliente restrito clamd: nenhum caminho/nome é enviado ao scanner."""
import re
import queue
import threading
import socket
import struct
import time
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo


class ClamAVUnavailable(Exception):
    pass


@dataclass(frozen=True)
class ScanResult:
    resultado: str
    assinatura: str = ""


class ClamAVClient:
    def __init__(self, host="clamd", port=3310, timeout=120, connect_timeout=3,
                 max_bytes=100 * 1024 * 1024, timezone="UTC"):
        self.host, self.port = host, port
        self.timeout, self.connect_timeout = timeout, connect_timeout
        self.max_bytes, self.timezone = max_bytes, timezone

    @staticmethod
    def _remaining(deadline):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ClamAVUnavailable("deadline")
        return remaining

    def _connect(self, deadline):
        if not self.host:
            raise ClamAVUnavailable("endpoint ausente")
        # getaddrinfo não obedece socket.settimeout. A resolução também recebe
        # orçamento; thread daemon não impede encerramento numa falha de DNS.
        deadline = min(deadline, time.monotonic() + self.connect_timeout)
        resolved = queue.Queue(maxsize=1)

        def resolve():
            try:
                resolved.put(socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM))
            except OSError as exc:
                resolved.put(exc)

        threading.Thread(target=resolve, daemon=True).start()
        try:
            addresses = resolved.get(timeout=self._remaining(deadline))
        except queue.Empty as exc:
            raise ClamAVUnavailable("DNS timeout") from exc
        if isinstance(addresses, OSError):
            raise ClamAVUnavailable("DNS indisponível") from addresses
        for family, kind, proto, _, address in addresses:
            sock = socket.socket(family, kind, proto)
            try:
                sock.settimeout(self._remaining(deadline))
                sock.connect(address)
                return sock
            except (OSError, ClamAVUnavailable):
                sock.close()
        raise ClamAVUnavailable("conexão indisponível")

    def _send(self, sock, data, deadline):
        sock.settimeout(self._remaining(deadline))
        sock.sendall(data)

    def _receive(self, sock, deadline):
        response = bytearray()
        while len(response) < 4096:
            sock.settimeout(self._remaining(deadline))
            chunk = sock.recv(4096 - len(response))
            if not chunk:
                raise ClamAVUnavailable("EOF")
            response.extend(chunk)
            if b"\0" in response:
                if response[-1:] != b"\0" or b"\0" in response[:-1]:
                    raise ClamAVUnavailable("framing")
                return response[:-1].decode("ascii", errors="strict")
        raise ClamAVUnavailable("resposta excessiva")

    def command(self, command):
        if command not in ("PING", "VERSION"):
            raise ValueError("comando não suportado")
        deadline = time.monotonic() + self.timeout
        try:
            with self._connect(deadline) as sock:
                self._send(sock, b"z" + command.encode() + b"\0", deadline)
                return self._receive(sock, deadline)
        except (OSError, UnicodeError, ValueError) as exc:
            raise ClamAVUnavailable("comando indisponível") from exc

    def ping(self):
        if self.command("PING") != "PONG":
            raise ClamAVUnavailable("PING inválido")
        return True

    def version(self):
        value = self.command("VERSION")
        match = re.fullmatch(r"ClamAV ([\d]+\.[\d]+\.[\d]+(?:[-\w.]*)?)/(\d+)/(.+)", value)
        if not match:
            raise ClamAVUnavailable("VERSION inválido")
        try:
            # clamd usa hora local sem offset; Compose fixa TZ=UTC.
            date = datetime.strptime(match[3], "%a %b %d %H:%M:%S %Y")
            date = date.replace(tzinfo=ZoneInfo(self.timezone))
        except (ValueError, KeyError) as exc:
            raise ClamAVUnavailable("data inválida") from exc
        return {"disponivel": True, "engine": match[1], "base": match[2],
                "atualizado_em": date.isoformat()}

    def scan(self, stream, tamanho):
        deadline = time.monotonic() + self.timeout
        try:
            stream.seek(0)
            if tamanho < 0 or tamanho > self.max_bytes:
                return ScanResult("inconclusivo")
            with self._connect(deadline) as sock:
                self._send(sock, b"zINSTREAM\0", deadline)
                total = 0
                while True:
                    self._remaining(deadline)
                    chunk = stream.read(min(65536, self.max_bytes - total + 1))
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > self.max_bytes or total > tamanho:
                        return ScanResult("inconclusivo")
                    self._send(sock, struct.pack("!I", len(chunk)) + chunk, deadline)
                if total != tamanho:
                    return ScanResult("inconclusivo")
                self._send(sock, b"\0\0\0\0", deadline)
                response = self._receive(sock, deadline)
            if response == "stream: OK":
                return ScanResult("limpo")
            match = re.fullmatch(r"stream: ([\x20-\x7e]{1,256}) FOUND", response)
            if match:
                signature = match[1]
                inconclusive = signature.startswith(("Heuristics.Limits.Exceeded", "Heuristics.Encrypted"))
                return ScanResult("inconclusivo" if inconclusive else "detectado", signature)
            raise ClamAVUnavailable("resposta inválida ou ERROR")
        except (OSError, UnicodeError, ValueError) as exc:
            raise ClamAVUnavailable("scan indisponível") from exc
        finally:
            try:
                stream.seek(0)
            except (OSError, ValueError) as exc:
                raise ClamAVUnavailable("reposicionamento falhou") from exc
