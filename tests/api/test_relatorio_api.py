from datetime import date, datetime, time
from io import BytesIO

import pytest
from flask.testing import FlaskClient

from tests.api.conftest import clean_tables, get_success_data
from gestaolegal.utils.request_context import sem_tenant

TABELAS = (
    "registro_entrada",
    "dias_marcados_plantao",
    "processos",
    "casos_atendidos",
    "casos",
    "atendidos",
    "atendido_xOrientacaoJuridica",
    "orientacao_juridica",
)


@pytest.fixture(autouse=True)
def _reset(app):
    with app.app_context():
        clean_tables(*TABELAS)
    yield


def _inserir_presenca(app, id_usuario: int, dia: date, entrada: str, saida: str, confirmacao="aberto", unidade_id: int = 1):
    from sqlalchemy import insert

    from gestaolegal.database.session import get_session
    from gestaolegal.database.tables import registro_entrada

    from gestaolegal.utils.tempo import brasilia_para_utc

    h_e, m_e = (int(x) for x in entrada.split(":"))
    h_s, m_s = (int(x) for x in saida.split(":"))
    # Horas informadas em Brasília; o banco guarda o instante em UTC.
    with app.app_context(), sem_tenant("teste: acesso direto ao banco"):
        session = get_session()
        session.execute(
            insert(registro_entrada).values(tenant_id=1, 
                data_entrada=brasilia_para_utc(datetime.combine(dia, time(h_e, m_e))),
                data_saida=brasilia_para_utc(datetime.combine(dia, time(h_s, m_s))),
                id_usuario=id_usuario,
                status=False,
                confirmacao=confirmacao,
                unidade_id=unidade_id,
            )
        )
        session.commit()


def _inserir_plantao(app, id_usuario: int, dia: date, status=True, confirmacao="aberto", unidade_id: int = 1):
    from sqlalchemy import insert

    from gestaolegal.database.session import get_session
    from gestaolegal.database.tables import dias_marcados_plantao, plantao

    with app.app_context(), sem_tenant("teste: acesso direto ao banco"):
        session = get_session()
        session.execute(
            insert(dias_marcados_plantao).values(tenant_id=1, 
                plantao_id=session.execute(insert(plantao).values(tenant_id=1, unidade_id=unidade_id)).lastrowid,
                data_marcada=dia,
                id_usuario=id_usuario,
                status=status,
                confirmacao=confirmacao,
                unidade_id=unidade_id,
            )
        )
        session.commit()


def _horarios(client: FlaskClient, headers, inicio: str, fim: str, usuarios: str | None = None):
    url = f"/api/relatorio/horarios?data_inicio={inicio}&data_final={fim}"
    if usuarios:
        url += f"&usuarios={usuarios}"
    return client.get(url, headers=headers)


class TestRelatorioHorarios:
    def test_lista_presencas_e_plantoes_do_periodo(self, client, auth_headers, non_admin_auth_headers, app):
        _inserir_presenca(app, 1, date(2024, 3, 4), "08:00", "12:00", "confirmar")
        _inserir_presenca(app, 2, date(2024, 3, 5), "13:00", "17:30")
        _inserir_presenca(app, 1, date(2024, 4, 1), "08:00", "12:00")  # fora do período
        _inserir_plantao(app, 1, date(2024, 3, 6))
        _inserir_plantao(app, 2, date(2024, 3, 6), status=False)  # marcação apagada
        _inserir_plantao(app, 2, date(2024, 3, 31))  # fora do período

        data = get_success_data(_horarios(client, auth_headers, "2024-03-01", "2024-03-30"))

        assert data["total_presencas"] == 2
        assert data["total_plantoes"] == 1
        primeira = data["presencas"][0]
        assert primeira["data"] == "2024-03-04"
        assert primeira["entrada"] == "08:00"
        assert primeira["saida"] == "12:00"
        assert primeira["confirmacao"] == "confirmar"
        assert primeira["nome"]
        assert data["plantoes"][0]["data"] == "2024-03-06"
        assert data["plantoes"][0]["id_usuario"] == 1

    def test_filtra_por_usuarios(self, client, auth_headers, non_admin_auth_headers, app):
        _inserir_presenca(app, 1, date(2024, 3, 4), "08:00", "12:00")
        _inserir_presenca(app, 2, date(2024, 3, 4), "08:00", "12:00")
        _inserir_plantao(app, 1, date(2024, 3, 6))
        _inserir_plantao(app, 2, date(2024, 3, 6))

        data = get_success_data(_horarios(client, auth_headers, "2024-03-01", "2024-03-30", "2"))
        assert [p["id_usuario"] for p in data["presencas"]] == [2]
        assert [p["id_usuario"] for p in data["plantoes"]] == [2]

        # "todos" e lista vazia não filtram.
        data = get_success_data(_horarios(client, auth_headers, "2024-03-01", "2024-03-30", "todos"))
        assert data["total_presencas"] == 2

    def test_inclui_o_ultimo_dia_inteiro(self, client, auth_headers, app):
        _inserir_presenca(app, 1, date(2024, 3, 30), "18:00", "22:00")
        data = get_success_data(_horarios(client, auth_headers, "2024-03-01", "2024-03-30"))
        assert data["total_presencas"] == 1

    def test_usuarios_invalidos(self, client, auth_headers):
        response = _horarios(client, auth_headers, "2024-03-01", "2024-03-30", "a,b")
        assert response.status_code == 400

    def test_datas_obrigatorias(self, client, auth_headers):
        response = client.get("/api/relatorio/horarios?data_inicio=2024-01-01", headers=auth_headers)
        assert response.status_code == 400

    def test_estagiario_nao_acessa(self, client, estagiario_auth_headers):
        response = _horarios(client, estagiario_auth_headers, "2024-03-01", "2024-03-30")
        assert response.status_code == 403

    def test_orientador_acessa(self, client, non_admin_auth_headers):
        response = _horarios(client, non_admin_auth_headers, "2024-03-01", "2024-03-30")
        assert response.status_code == 200


def _relatorio(client: FlaskClient, headers, rota: str, inicio: str, fim: str, areas: str | None = None):
    url = f"/api/relatorio/{rota}?data_inicio={inicio}&data_final={fim}"
    if areas:
        url += f"&areas={areas}"
    return client.get(url, headers=headers)


PERIODO_AMPLO = ("2020-01-01", "2099-12-31")


class TestRelatorioPorUnidade:
    """Os cinco relatórios contam apenas a unidade ativa."""

    def test_casos_cadastrados_e_por_status_contam_so_a_unidade_ativa(
        self, client, auth_headers, auth_headers_nl, sample_caso_data
    ):
        assert client.post("/api/caso/", json=sample_caso_data, headers=auth_headers).status_code == 201
        for _ in range(2):
            assert (
                client.post("/api/caso/", json=sample_caso_data, headers=auth_headers_nl).status_code
                == 201
            )

        inicio, fim = PERIODO_AMPLO
        bh = get_success_data(_relatorio(client, auth_headers, "casos-cadastrados", inicio, fim))
        nl = get_success_data(_relatorio(client, auth_headers_nl, "casos-cadastrados", inicio, fim))
        assert bh["total"] == 1
        assert nl["total"] == 2

        bh = get_success_data(_relatorio(client, auth_headers, "casos-por-status", inicio, fim))
        nl = get_success_data(_relatorio(client, auth_headers_nl, "casos-por-status", inicio, fim))
        assert bh["total"] == 1
        assert nl["total"] == 2

    def test_casos_por_orientacao_conta_so_a_unidade_ativa(
        self, client, auth_headers, auth_headers_nl, sample_orientacao_data
    ):
        assert (
            client.post(
                "/api/orientacao_juridica/", json=sample_orientacao_data, headers=auth_headers
            ).status_code
            == 201
        )

        inicio, fim = PERIODO_AMPLO
        bh = get_success_data(_relatorio(client, auth_headers, "casos-por-orientacao", inicio, fim))
        nl = get_success_data(_relatorio(client, auth_headers_nl, "casos-por-orientacao", inicio, fim))
        assert bh["total"] == 1
        assert nl["total"] == 0

    def test_horarios_ignora_presenca_e_plantao_de_outra_unidade(
        self, client, auth_headers, auth_headers_nl, app
    ):
        _inserir_presenca(app, 1, date(2024, 3, 4), "08:00", "12:00", unidade_id=1)
        _inserir_presenca(app, 1, date(2024, 3, 5), "08:00", "12:00", unidade_id=2)
        _inserir_plantao(app, 1, date(2024, 3, 6), unidade_id=1)
        _inserir_plantao(app, 1, date(2024, 3, 7), unidade_id=2)

        bh = get_success_data(_horarios(client, auth_headers, "2024-03-01", "2024-03-30"))
        assert [p["data"] for p in bh["presencas"]] == ["2024-03-04"]
        assert [p["data"] for p in bh["plantoes"]] == ["2024-03-06"]

        nl = get_success_data(_horarios(client, auth_headers_nl, "2024-03-01", "2024-03-30"))
        assert [p["data"] for p in nl["presencas"]] == ["2024-03-05"]
        assert [p["data"] for p in nl["plantoes"]] == ["2024-03-07"]


def _inserir_caso(
    app,
    descricao: str | None = None,
    unidade_id: int = 1,
    assistidos: tuple[str, ...] = (),
    processos: tuple[str | None, ...] = (),
    situacao: str = "aguardando_deferimento",
    area: str = "civel",
    criado: datetime = datetime(2024, 3, 10, 12),
    id_orientador: int | None = None,
    id_estagiario: int | None = None,
    status: bool = True,
) -> int:
    from sqlalchemy import insert

    from gestaolegal.database.session import get_session
    from gestaolegal.database.tables import atendidos, casos, casos_atendidos
    from gestaolegal.database.tables import processos as t_processos

    with app.app_context(), sem_tenant("teste: acesso direto ao banco"):
        session = get_session()
        comum = {"tenant_id": 1, "unidade_id": unidade_id}
        id_caso = session.execute(
            insert(casos).values(
                **comum,
                id_usuario_responsavel=1,
                area_direito=area,
                data_criacao=criado,
                id_criado_por=1,
                situacao_deferimento=situacao,
                status=status,
                descricao=descricao,
                id_orientador=id_orientador,
                id_estagiario=id_estagiario,
            )
        ).lastrowid
        for nome in assistidos:
            id_atendido = session.execute(
                insert(atendidos).values(**comum, nome=nome, status=1)
            ).lastrowid
            session.execute(
                insert(casos_atendidos).values(tenant_id=1, id_caso=id_caso, id_atendido=id_atendido)
            )
        for i, numero in enumerate(processos):
            session.execute(
                insert(t_processos).values(
                    **comum,
                    especie="judicial",
                    numero=numero,
                    # O último de três é excluído (soft delete) e não aparece.
                    status=not (len(processos) == 3 and i == 2),
                    id_caso=id_caso,
                    id_criado_por=1,
                )
            )
        session.commit()
        return id_caso


def _relacao(client: FlaskClient, headers, query: str = ""):
    inicio, fim = PERIODO_AMPLO
    return client.get(
        f"/api/relatorio/casos-relacao?data_inicio={inicio}&data_final={fim}{query}",
        headers=headers,
    )


class TestRelacaoDeCasos:
    def test_uma_linha_por_caso_com_as_colunas(self, client, auth_headers, app):
        importado = _inserir_caso(
            app,
            descricao="Antigo caso #550 — Minha DAJ.\n\nInterdição.",
            assistidos=("Bruna", "Ana"),
            processos=("50039755220258130188", "1007099-77.2026.8.13.0188", "0000000-00.2020.8.13.0001"),
            situacao="deferido",
            id_orientador=1,
            id_estagiario=1,
        )
        novo = _inserir_caso(app, descricao="Cita o antigo caso #12 — Minha DAJ. no meio", situacao="arquivado")
        _inserir_caso(app, status=False)  # excluído
        _inserir_caso(app, criado=datetime(2019, 1, 1))  # fora do período

        data = get_success_data(_relacao(client, auth_headers))

        assert data["total"] == 2
        primeiro, segundo = data["items"]
        assert primeiro["caso"] == importado
        assert primeiro["caso_original"] == "550 (Minha DAJ)"
        assert primeiro["unidade"] == "Belo Horizonte"
        assert primeiro["deferimento"] == "Ativo"
        assert primeiro["assistidos"] == "Ana; Bruna"
        assert primeiro["orientadores"] and primeiro["orientadores"] == primeiro["estagiarios"]
        assert primeiro["processos"] == "1007099-77.2026.8.13.0188; 5003975-52.2025.8.13.0188"
        assert segundo == {
            "caso": novo,
            "caso_original": "",
            "unidade": "Belo Horizonte",
            "deferimento": "Arquivado",
            "assistidos": "",
            "orientadores": "",
            "estagiarios": "",
            "processos": "",
        }

    @pytest.mark.parametrize(
        "descricao",
        [
            "Antigo caso #7 — Nova Lima.\n\nGUARDA",
            # Texto rico (#524): a marca dentro de parágrafo, com formatação e entidades.
            "<p>Antigo caso #7 — Nova Lima.</p><p>GUARDA</p>",
            "<p><strong>Antigo caso</strong> #7 &mdash; <em>Nova Lima</em>.</p>",
            "<p>Antigo caso #7&nbsp;&#8212; Nova Lima. GUARDA</p>",
        ],
    )
    def test_caso_original_em_texto_e_em_html(self, descricao):
        from gestaolegal.services.relatorio_service import caso_original

        assert caso_original(descricao) == "7 (Nova Lima)"

    @pytest.mark.parametrize(
        "descricao",
        [None, "", "Antigo caso 7 do Minha DAJ", "<p>Cita o antigo caso #7 — Nova Lima.</p>", "<p></p>"],
    )
    def test_sem_marca_no_comeco_nao_ha_caso_original(self, descricao):
        from gestaolegal.services.relatorio_service import caso_original

        assert caso_original(descricao) == ""

    def test_caso_salvo_pelo_editor_rico_mantem_o_caso_original(self, client, auth_headers, sample_caso_data):
        # Caminho real do #524: a API limpa o HTML e grava descricao e descricao_busca.
        criados = [
            client.post("/api/caso/", json={**sample_caso_data, "descricao": d}, headers=auth_headers)
            for d in (
                "<p><strong>Antigo caso</strong> #550 &mdash; <em>Minha DAJ</em>.</p><p>Inventário.</p>",
                "Antigo caso #7 — Nova Lima.\nTexto antigo, sem HTML.",
                "<p>Caso novo; cita o antigo caso #12 — Minha DAJ. no meio.</p>",
            )
        ]
        assert [r.status_code for r in criados] == [201, 201, 201]
        inicio, fim = PERIODO_AMPLO
        items = get_success_data(
            client.get(f"/api/relatorio/casos-relacao?data_inicio={inicio}&data_final={fim}", headers=auth_headers)
        )["items"]
        assert [i["caso_original"] for i in items] == ["550 (Minha DAJ)", "7 (Nova Lima)", ""]

    def test_marca_em_html_formatado_passa_pelo_corte_do_banco(self, client, auth_headers, app):
        # O banco devolve só o começo da descrição; as tags também gastam esse espaço.
        _inserir_caso(
            app,
            descricao='<p><strong><em><u>Antigo caso</u></em></strong> #550 &mdash; '
            '<a href="https://exemplo.invalid/um/caminho/longo" target="_blank" '
            'rel="noopener noreferrer nofollow">Minha DAJ</a>.</p>' + "<p>texto</p>" * 50,
        )
        assert get_success_data(_relacao(client, auth_headers))["items"][0]["caso_original"] == "550 (Minha DAJ)"

    def test_filtra_por_area_e_unidade_ativa(self, client, auth_headers, auth_headers_nl, app):
        civel = _inserir_caso(app, area="civel")
        _inserir_caso(app, area="penal")
        nl = _inserir_caso(app, unidade_id=2)

        assert [i["caso"] for i in get_success_data(_relacao(client, auth_headers, "&areas=civel"))["items"]] == [civel]
        assert [i["caso"] for i in get_success_data(_relacao(client, auth_headers_nl))["items"]] == [nl]

    def test_baixa_xlsx_com_as_linhas(self, client, auth_headers, app):
        from openpyxl import load_workbook

        _inserir_caso(app, descricao="Antigo caso #550 — Minha DAJ.", assistidos=("=1+1",))
        response = _relacao(client, auth_headers, "&formato=xlsx")

        assert response.status_code == 200
        assert response.mimetype.endswith("spreadsheetml.sheet")
        assert "relacao-casos_2020-01-01_2099-12-31.xlsx" in response.headers["Content-Disposition"]
        planilha = load_workbook(BytesIO(response.data)).active
        linhas = list(planilha.values)
        assert linhas[0][:2] == ("Nº do caso atual", "Nº do caso original")
        assert planilha.freeze_panes == "A2"
        assert planilha["E2"].alignment.wrap_text
        assert planilha.column_dimensions["E"].width == 40
        assert planilha.page_setup.orientation == "landscape"
        assert (planilha.page_setup.fitToWidth, planilha.page_setup.fitToHeight) == (1, 0)
        assert planilha.sheet_properties.pageSetUpPr.fitToPage
        assert planilha.print_title_rows == "$1:$1"
        assert linhas[1][1:5] == ("550 (Minha DAJ)", "Belo Horizonte", "Aguardando Deferimento", "=1+1")
        assert len(linhas) == 2

    def test_baixa_pdf_com_fonte_unicode(self, client, auth_headers, app):
        _inserir_caso(app, descricao="Antigo caso #550 — Minha DAJ.", assistidos=("Dvořák “Ñandú” Ελένη",))
        response = _relacao(client, auth_headers, "&formato=pdf")

        assert response.status_code == 200
        assert response.mimetype == "application/pdf"
        pdf = response.data
        assert pdf.startswith(b"%PDF")
        assert b"/FontFile2" in pdf  # TTF embutida
        # Mapa de glifos para Unicode (o que o leitor extrai): fora do latin-1
        # (ř, aspas curvas, travessão, grego) sai como é, nunca como "?".
        for codigo in (b"<0159>", b"<201C>", b"<2014>", b"<0395>"):
            assert codigo in pdf
        assert b"<003F>" not in pdf

    @pytest.mark.parametrize("nome", ["=1+1", "+123", "-123", "@nome"])
    def test_xlsx_grava_texto_com_cara_de_formula_como_texto(self, client, auth_headers, app, nome):
        from openpyxl import load_workbook

        _inserir_caso(app, assistidos=(nome,))
        celula = load_workbook(BytesIO(_relacao(client, auth_headers, "&formato=xlsx").data)).active["E2"]
        assert (celula.value, celula.data_type) == (nome, "s")

    def test_marca_alem_do_corte_do_banco_le_a_descricao_inteira(self, client, auth_headers, app):
        from gestaolegal.repositories.relatorio_repository import CORTE_DESCRICAO

        link = "https://exemplo.invalid/" + "caminho/" * 60
        descricao = f'<p>Antigo caso #550 — <a href="{link}">Minha DAJ</a>.</p><p>texto</p>'
        assert descricao.index("Minha DAJ") > CORTE_DESCRICAO  # a marca termina depois do corte
        _inserir_caso(app, descricao=descricao)
        _inserir_caso(app, descricao="<p>Outro assunto</p>" + "<p>texto</p>" * 100)

        items = get_success_data(_relacao(client, auth_headers))["items"]
        assert [i["caso_original"] for i in items] == ["550 (Minha DAJ)", ""]

    @pytest.mark.parametrize(
        ("prefixo", "le_inteira"),
        [
            ("<p>Antigo caso #550 — <a href=\"" + "x" * 400, True),
            ('<p><a href="' + "x" * 400, True),  # só marcação até o corte
            ("<p>Outro assunto</p>" + "x" * 400, False),  # texto visível já descarta a marca
            ("Antigo caso #550 — Minha DAJ." + "x" * 400, False),  # marca achada no prefixo
            ("<p>Antigo caso #550 — <a href=", False),  # descrição inteira, sem corte
        ],
    )
    def test_quando_ler_a_descricao_inteira(self, prefixo, le_inteira):
        from gestaolegal.repositories.relatorio_repository import CORTE_DESCRICAO
        from gestaolegal.services.relatorio_service import marca_pode_estar_alem

        assert marca_pode_estar_alem(prefixo[:CORTE_DESCRICAO]) is le_inteira

    @pytest.mark.parametrize(
        ("prefixo", "esperado"),
        [
            ('<p>Antigo caso #550 — <a href="https://exemplo.inv', "<p>Antigo caso #550 — "),
            ("<p>Antigo caso #550 — Minha DAJ.</p><p>a", "<p>Antigo caso #550 — Minha DAJ.</p><p>a"),
            ("Antigo caso #550 — Minha DAJ. a < b", "Antigo caso #550 — Minha DAJ. a "),
        ],
    )
    def test_tag_aberta_pelo_corte_sai_antes_da_conversao(self, prefixo, esperado):
        # O HTMLParser do Python 3.11.13 (o do CI) devolve a tag cortada como texto.
        from gestaolegal.services.relatorio_service import sem_tag_cortada

        assert sem_tag_cortada(prefixo) == esperado

    def test_caso_original_ignora_tag_cortada_mesmo_lida_como_texto(self):
        from gestaolegal.services.relatorio_service import caso_original

        # Como o 3.11.13 entrega o prefixo cortado: a sobra da tag vira texto.
        assert caso_original('Antigo caso #550 — <a href="https://exemplo.invalid/x') == ""

    def test_pdf_troca_caractere_sem_glifo_por_marcador_visivel(self, client, auth_headers, app):
        from gestaolegal.services.relatorio_exportacao import _exibivel

        assert _exibivel("王小明 da Silva") == ("□□□ da Silva", True)
        assert _exibivel("Dvořák Ελένη") == ("Dvořák Ελένη", False)

        _inserir_caso(app, assistidos=("Ana",))
        sem_troca = _relacao(client, auth_headers, "&formato=pdf").data
        _inserir_caso(app, assistidos=("王小明 da Silva",))
        com_troca = _relacao(client, auth_headers, "&formato=pdf").data
        # O marcador (U+25A1) só aparece com troca: na célula e no aviso do rodapé.
        assert b"<25A1>" not in sem_troca
        assert b"<25A1>" in com_troca
        assert b"<738B>" not in com_troca  # 王 não vai para o PDF

    def test_pdf_de_caso_com_muitos_vinculos(self, client, auth_headers, app):
        _inserir_caso(
            app,
            assistidos=tuple(f"Assistido Número {i} da Silva Pereira" for i in range(400)),
            processos=tuple(f"{i:07d}-52.2025.8.13.0188" for i in range(400)),
        )
        _inserir_caso(app, assistidos=("Ana",))
        response = _relacao(client, auth_headers, "&formato=pdf")

        assert response.status_code == 200
        assert response.data.startswith(b"%PDF")

    @pytest.mark.parametrize("texto", ["a\n" * 70, "\n" * 140])
    def test_pdf_divide_celula_curta_com_muitas_quebras(self, texto):
        # Poucos caracteres e muitas linhas: a altura vem das quebras, não do tamanho.
        from fpdf import FPDF

        from gestaolegal.services.relatorio_exportacao import LINHAS_POR_CELULA, _pedacos, para_pdf

        assert len(texto) < 150
        linhas = [[1, "", "", "", texto, "", "", ""], [2, "", "", "", "Ana", "", "", ""]]
        larguras = [14, 24, 22, 22, 60, 38, 38, 63]
        assert para_pdf("Relação", "Período", list("12345678"), linhas, larguras).startswith(b"%PDF")

        medidor = FPDF()
        medidor.add_page()
        medidor.set_font("Helvetica", size=7)
        pedacos = _pedacos(medidor, texto, 60)
        assert len(pedacos) > 1
        assert all(p.count("\n") < LINHAS_POR_CELULA for p in pedacos)
        assert sum(p.count("a") for p in pedacos) == texto.count("a")

    def test_formato_invalido(self, client, auth_headers):
        assert _relacao(client, auth_headers, "&formato=csv").status_code == 400

    def test_estagiario_nao_acessa(self, client, estagiario_auth_headers):
        assert _relacao(client, estagiario_auth_headers).status_code == 403
        assert _relacao(client, estagiario_auth_headers, "&formato=xlsx").status_code == 403

    def test_orientador_acessa(self, client, non_admin_auth_headers):
        assert _relacao(client, non_admin_auth_headers).status_code == 200
