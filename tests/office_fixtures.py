"""Contêineres sintéticos mínimos para testar assinaturas e streams, sem documentos reais."""
import io
import struct
import zipfile


def pacote(**entradas: bytes) -> bytes:
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, 'w') as zf:
        for nome, conteudo in entradas.items():
            zf.writestr(nome, conteudo)
    return saida.getvalue()


def ole_com_streams(streams: dict[str, bytes]) -> bytes:
    """CFBF v3: diretório, uma FAT e streams regulares de 4096 bytes.

    Não usa mini-FAT nem executa conteúdo. Permite diretórios aninhados para
    distinguir um stream de macro de texto que só menciona o seu nome.
    """
    livre, fim, fat = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD
    nos = [{'nome': 'Root Entry', 'tipo': 5, 'filhos': [], 'dados': None}]
    caminhos = {(): 0}
    for caminho, dados in streams.items():
        partes = tuple(caminho.split('/'))
        for i, nome in enumerate(partes, 1):
            prefixo = partes[:i]
            if prefixo not in caminhos:
                indice = len(nos)
                caminhos[prefixo] = indice
                nos[caminhos[prefixo[:-1]]]['filhos'].append(indice)
                nos.append({'nome': nome, 'tipo': 2 if i == len(partes) else 1,
                            'filhos': [], 'dados': dados if i == len(partes) else None})
    setores_dir = (len(nos) + 3) // 4
    tabela_fat = [fat] + [i + 2 if i + 1 < setores_dir else fim for i in range(setores_dir)]
    dados_streams = bytearray()
    for no in nos:
        no['inicio'] = fim
        if no['tipo'] == 2:
            no['inicio'] = len(tabela_fat)
            inicio = len(tabela_fat)
            tabela_fat.extend([inicio + i + 1 if i < 7 else fim for i in range(8)])
            dados_streams.extend(no['dados'].ljust(4096, b'\0'))
    assert len(tabela_fat) <= 128
    direita = {}
    for no in nos:
        filhos = no['filhos']
        direita.update({a: b for a, b in zip(filhos, filhos[1:])})
    diretorio = bytearray()
    for i, no in enumerate(nos):
        nome = (no['nome'] + '\0').encode('utf-16le')
        entrada = bytearray(128)
        entrada[:len(nome)] = nome
        struct.pack_into('<HBBIII', entrada, 64, len(nome), no['tipo'], 1,
                         livre, direita.get(i, livre), no['filhos'][0] if no['filhos'] else livre)
        struct.pack_into('<IQ', entrada, 116, no['inicio'], 4096 if no['tipo'] == 2 else 0)
        diretorio.extend(entrada)
    cabecalho = bytearray(512)
    cabecalho[:8] = bytes.fromhex('D0 CF 11 E0 A1 B1 1A E1')
    struct.pack_into('<HHHHH', cabecalho, 24, 0x3E, 3, 0xFFFE, 9, 6)
    struct.pack_into('<IIIIIIIII', cabecalho, 40, 0, 1, 1, 0, 4096, fim, 0, fim, 0)
    struct.pack_into('<109I', cabecalho, 76, 0, *([livre] * 108))
    return bytes(cabecalho) + struct.pack('<128I', *(tabela_fat + [livre] * (128 - len(tabela_fat)))) + bytes(diretorio).ljust(setores_dir * 512, b'\0') + bytes(dados_streams)
