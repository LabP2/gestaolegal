import io
import struct
import time
from unittest.mock import Mock

import pytest

from gestaolegal.services.clamav_client import ClamAVClient, ClamAVUnavailable


class BoundedStream(io.BytesIO):
    def read(self, size=-1):
        assert 0 < size <= 65536
        return super().read(size)


def socket_fake(monkeypatch, responses):
    sock = Mock()
    sock.__enter__ = Mock(return_value=sock)
    sock.__exit__ = Mock(return_value=False)
    sock.recv.side_effect = responses
    monkeypatch.setattr(ClamAVClient, '_connect', lambda *args: sock)
    return sock


def test_framing_fragmentacao_e_reposicionamento(monkeypatch):
    sock = socket_fake(monkeypatch, [b'stre', b'am: OK', b'\0'])
    stream = BoundedStream(b'a' * 65537)
    assert ClamAVClient().scan(stream, 65537).resultado == 'limpo'
    sent = [c.args[0] for c in sock.sendall.call_args_list]
    assert sent == [b'zINSTREAM\0', struct.pack('!I', 65536) + b'a' * 65536,
                    struct.pack('!I', 1) + b'a', b'\0' * 4]
    assert stream.tell() == 0
    sock.__exit__.assert_called_once()


@pytest.mark.parametrize('response', [b'', b'OK\0', b'stream: OKAY\0', b'stream: error ERROR\0',
                                      b'stream: OK', b'a' * 4096, b'stream: OK\0oops', b'\xff\0'])
def test_respostas_invalidas_fecham_socket(monkeypatch, response):
    sock = socket_fake(monkeypatch, [response, b''])
    stream = BoundedStream(b'abc')
    with pytest.raises(ClamAVUnavailable):
        ClamAVClient().scan(stream, 3)
    assert stream.tell() == 0
    sock.__exit__.assert_called_once()


@pytest.mark.parametrize(('signature', 'expected'), [('Eicar-Test-Signature', 'detectado'),
    ('Heuristics.Limits.Exceeded.MaxScanSize', 'inconclusivo'),
    ('Heuristics.Encrypted.PDF', 'inconclusivo')])
def test_found(monkeypatch, signature, expected):
    socket_fake(monkeypatch, [f'stream: {signature} FOUND\0'.encode()])
    assert ClamAVClient().scan(io.BytesIO(b'x'), 1).resultado == expected


def test_teto_exato_e_byte_adicional(monkeypatch):
    socket_fake(monkeypatch, [b'stream: OK\0'])
    client = ClamAVClient(max_bytes=4)
    assert client.scan(BoundedStream(b'abcd'), 4).resultado == 'limpo'
    assert client.scan(BoundedStream(b'abcde'), 4).resultado == 'inconclusivo'
    assert client.scan(BoundedStream(b'abc'), 4).resultado == 'inconclusivo'
    assert client.scan(BoundedStream(b'abcde'), 5).resultado == 'inconclusivo'


@pytest.mark.parametrize('phase', ['sendall', 'recv'])
def test_timeout(monkeypatch, phase):
    sock = socket_fake(monkeypatch, [b'stream: OK\0'])
    getattr(sock, phase).side_effect = TimeoutError()
    stream = BoundedStream(b'x')
    with pytest.raises(ClamAVUnavailable):
        ClamAVClient().scan(stream, 1)
    assert stream.tell() == 0
    sock.__exit__.assert_called_once()


def test_deadline_total(monkeypatch):
    sock = socket_fake(monkeypatch, [b'stream: OK\0'])
    clock = iter([0, 0, 0, 121])
    monkeypatch.setattr(time, 'monotonic', lambda: next(clock))
    with pytest.raises(ClamAVUnavailable):
        ClamAVClient().scan(BoundedStream(b'x'), 1)
    sock.__exit__.assert_called_once()


def test_version_timezone(monkeypatch):
    socket_fake(monkeypatch, [b'ClamAV 1.5.5/12345/Wed Dec  9 08:00:00 2026\0'])
    assert ClamAVClient().version() == {'disponivel': True, 'engine': '1.5.5',
        'base': '12345', 'atualizado_em': '2026-12-09T08:00:00+00:00'}


@pytest.mark.parametrize('response', [b'ClamAV 1.5.5\0', b'ClamAV 1.5.5/123/no date\0', b'ERROR\0'])
def test_version_invalida(monkeypatch, response):
    socket_fake(monkeypatch, [response])
    with pytest.raises(ClamAVUnavailable):
        ClamAVClient().version()


def test_ping(monkeypatch):
    socket_fake(monkeypatch, [b'PONG\0'])
    assert ClamAVClient().ping()


def test_endpoint_vazio_nao_libera():
    with pytest.raises(ClamAVUnavailable):
        ClamAVClient(host='').scan(io.BytesIO(b'x'), 1)


def test_falha_seek_final_nao_libera(monkeypatch):
    socket_fake(monkeypatch, [b'stream: OK\0'])
    stream = Mock()
    stream.seek.side_effect = [None, OSError()]
    stream.read.side_effect = [b'x', b'']
    with pytest.raises(ClamAVUnavailable):
        ClamAVClient().scan(stream, 1)
