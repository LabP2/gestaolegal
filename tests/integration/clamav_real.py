"""Executado explicitamente pelo Compose; EICAR só existe em memória."""
import io
import zipfile
from gestaolegal.services.clamav_client import ClamAVClient


def eicar():
    return b'X5O!P%@AP[4\\PZX54(P^)7CC)7}$' + b'EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*'


def test_scanner_real():
    client = ClamAVClient()
    assert client.ping()
    print(client.version())
    assert client.scan(io.BytesIO(b'Conteudo de teste'), 17).resultado == 'limpo'
    sample = eicar()
    assert client.scan(io.BytesIO(sample), len(sample)).resultado == 'detectado'
    size = 100 * 1024 * 1024
    with __import__('tempfile').TemporaryFile() as stream:
        # Texto sintético por blocos; não alocar 100 MiB na memória.
        for _ in range(100):
            stream.write(b'a' * 1024 * 1024)
        assert client.scan(stream, size).resultado == 'limpo'
        stream.seek(0, 2)
        stream.write(b'a')
        assert client.scan(stream, size + 1).resultado == 'inconclusivo'


def test_expansao_excessiva():
    with __import__('tempfile').TemporaryFile() as stream:
        with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as archive:
            for index in range(6):
                with archive.open(f'synthetic-{index}.txt', 'w') as content:
                    for _ in range(80):
                        content.write(b'a' * 1024 * 1024)
        size = stream.tell()
        assert ClamAVClient().scan(stream, size).resultado == 'inconclusivo'
