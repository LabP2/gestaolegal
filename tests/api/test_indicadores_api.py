"""Indicadores do dashboard (docs/plano-dashboard-inteligencia.md, §4 e §7)."""

import importlib
from datetime import datetime
from decimal import Decimal

import pytest
from sqlalchemy import delete, func, insert, select

from gestaolegal.database.session import get_session
from gestaolegal.database.tables import (
    assistidos,
    assistidos_pessoa_juridica,
    atendido_xOrientacaoJuridica,
    atendidos,
    casos,
    casos_atendidos,
    orientacao_juridica,
    usuarios,
    usuarios_unidades,
)
from gestaolegal.services.relatorio_service import SALARIO_MINIMO
from gestaolegal.utils.request_context import sem_tenant
from gestaolegal.utils.tempo import brasilia_para_utc
from tests.api.conftest import (
    TENANT_OUTRO,
    UNIDADE_BH,
    UNIDADE_NL,
    UNIDADE_OUTRO,
    criar_usuario,
    get_success_data,
    headers_para,
)

SENHA = "senhateste123"
PERIODO = {"data_inicio": "2031-01-01", "data_final": "2031-12-31"}
DATA = datetime(2031, 6, 15, 15)
SM = SALARIO_MINIMO[1]
# O pacote exporta o blueprint com o mesmo nome do módulo.
relatorio_controller = importlib.import_module("gestaolegal.controllers.relatorio_controller")


# Do mais dependente para o menos: o vínculo sai antes do registro.
TABELAS_DO_MODULO = (
    (casos_atendidos, casos_atendidos.c.id_caso, casos),
    (
        atendido_xOrientacaoJuridica,
        atendido_xOrientacaoJuridica.c.id_orientacaoJuridica,
        orientacao_juridica,
    ),
    (assistidos_pessoa_juridica, assistidos_pessoa_juridica.c.id, assistidos_pessoa_juridica),
    (assistidos, assistidos.c.id, assistidos),
    (casos, casos.c.id, casos),
    (orientacao_juridica, orientacao_juridica.c.id, orientacao_juridica),
    (atendidos, atendidos.c.id, atendidos),
)


@pytest.fixture(autouse=True)
def _reset(app):
    """Apaga só o que o teste criou (ids acima do maior de antes).

    Apagar os casos dos outros módulos faria o SQLite reaproveitar ids que
    processos e eventos antigos ainda apontam. Por isso os testes usam um
    período (2030 a 2033) e uma área (`ind_area`) que ninguém mais usa.
    """
    with app.app_context(), sem_tenant("teste: maiores ids antes do teste"):
        session = get_session()
        maiores = {
            dono.name: session.execute(select(func.coalesce(func.max(dono.c.id), 0))).scalar()
            for _, _, dono in TABELAS_DO_MODULO
        }
    yield
    with app.app_context(), sem_tenant("teste: limpeza dos dados deste módulo"):
        session = get_session()
        for tabela, coluna, dono in TABELAS_DO_MODULO:
            session.execute(delete(tabela).where(coluna > maiores[dono.name]))
        ids = select(usuarios.c.id).where(usuarios.c.email.like("ind-%"))
        session.execute(
            delete(usuarios_unidades).where(usuarios_unidades.c.usuario_id.in_(ids))
        )
        session.execute(delete(usuarios).where(usuarios.c.email.like("ind-%")))
        session.commit()


def _inserir(app, tabela, **valores) -> int:
    with app.app_context(), sem_tenant("teste: acesso direto ao banco"):
        session = get_session()
        resultado = session.execute(insert(tabela).values(**valores))
        session.commit()
        return resultado.inserted_primary_key[0] if resultado.inserted_primary_key else 0


def _caso(app, *, pessoas=(), unidade_id=UNIDADE_BH, tenant_id=1, data=DATA, **extra):
    id_caso = _inserir(
        app,
        casos,
        **{
            "tenant_id": tenant_id,
            "unidade_id": unidade_id,
            "id_usuario_responsavel": 1,
            "id_criado_por": 1,
            "area_direito": "penal",
            "situacao_deferimento": "ativo",
            "status": True,
            "data_criacao": data,
            **extra,
        },
    )
    for pessoa in pessoas:
        _inserir(app, casos_atendidos, tenant_id=tenant_id, id_caso=id_caso, id_atendido=pessoa)
    return id_caso


def _orientacao(app, *, pessoas=(), unidade_id=UNIDADE_BH, tenant_id=1, data=DATA, **extra):
    id_orientacao = _inserir(
        app,
        orientacao_juridica,
        **{
            "tenant_id": tenant_id,
            "unidade_id": unidade_id,
            "area_direito": "civel",
            "descricao": "ind",
            "status": 1,
            "data_criacao": data,
            **extra,
        },
    )
    for pessoa in pessoas:
        _inserir(
            app,
            atendido_xOrientacaoJuridica,
            tenant_id=tenant_id,
            id_orientacaoJuridica=id_orientacao,
            id_atendido=pessoa,
        )
    return id_orientacao


def _pessoa(app, *, ficha=None, fichas=None, cnpj=None, tenant_id=1, unidade_id=UNIDADE_BH):
    """Atendido e, se pedido, ficha(s) socioeconômica(s)."""
    id_atendido = _inserir(
        app,
        atendidos,
        tenant_id=tenant_id,
        unidade_id=unidade_id,
        nome="ind-pessoa",
        cnpj=cnpj,
        status=1,
    )
    for f in fichas or ([ficha] if ficha is not None else []):
        _ficha(app, id_atendido, tenant_id=tenant_id, **f)
    return id_atendido


def _ficha(app, id_atendido, *, tenant_id=1, pj=False, **campos) -> int:
    id_ficha = _inserir(
        app,
        assistidos,
        **{
            "tenant_id": tenant_id,
            "id_atendido": id_atendido,
            "sexo": "F",
            "profissao": "x",
            "raca": "parda",
            "rg": "x",
            "grau_instrucao": "x",
            "salario": 0,
            "beneficio": "x",
            "contribui_inss": "x",
            "qtd_pessoas_moradia": 1,
            "renda_familiar": 500,
            "participacao_renda": "x",
            "tipo_moradia": "x",
            "possui_outros_imoveis": False,
            "possui_veiculos": False,
            "doenca_grave_familia": "x",
            **campos,
        },
    )
    if pj:
        _inserir(
            app,
            assistidos_pessoa_juridica,
            tenant_id=tenant_id,
            id_assistido=id_ficha,
            enquadramento="x",
        )
    return id_ficha


def _usuario(app, email, urole="estag_direito", status=True, tenant_id=1):
    with app.app_context():
        return criar_usuario(email, SENHA, urole, email, status=status, tenant_id=tenant_id)


def _get(client, headers, rota, **params):
    return client.get(f"/api/relatorio/indicadores/{rota}", headers=headers, query_string=params)


def _ok(client, headers, rota, **params):
    params = {**PERIODO, **params} if rota != "carga" else params
    resposta = _get(client, headers, rota, **params)
    assert resposta.status_code == 200, resposta.get_json()
    return get_success_data(resposta)


def _dist(client, headers, metrica, dimensao, **params):
    data = _ok(client, headers, "distribuicao", metrica=metrica, dimensao=dimensao, **params)
    return {i["chave"]: i["quantidade"] for i in data["itens"]}, data


class TestAcesso:
    ROTAS = (
        ("serie", {"metrica": "casos"}),
        ("distribuicao", {"metrica": "casos", "dimensao": "area"}),
        ("carga", {"papel": "orientador"}),
    )

    def test_papeis(
        self, client, app, auth_headers, prof_auth_headers, non_admin_auth_headers,
        estagiario_auth_headers,
    ):
        negados = [estagiario_auth_headers]
        for urole in ("colab_ext", "colab_proj"):
            _usuario(app, f"ind-{urole}@gl.com", urole)
            negados.append(headers_para(client, f"ind-{urole}@gl.com", SENHA))
        for rota, params in self.ROTAS:
            for headers in (auth_headers, prof_auth_headers, non_admin_auth_headers):
                assert _get(client, headers, rota, **PERIODO, **params).status_code == 200
            for headers in negados:
                assert _get(client, headers, rota, **PERIODO, **params).status_code == 403

    def test_perfil_tem_papeis_proprios(self, client, prof_auth_headers, auth_headers, monkeypatch):
        monkeypatch.setattr(relatorio_controller, "PERFIL_ROLES", ("admin",))
        for params in (
            {"metrica": "casos", "dimensao": "sexo"},
            {"metrica": "casos", "dimensao": "faixa_renda"},
            {"metrica": "casos", "dimensao": "area", "raca": "parda"},
        ):
            assert _get(client, prof_auth_headers, "distribuicao", **PERIODO, **params).status_code == 403
            assert _get(client, auth_headers, "distribuicao", **PERIODO, **params).status_code == 200
        assert _get(client, prof_auth_headers, "serie", **PERIODO, metrica="casos", sexo="F").status_code == 403
        # Sem perfil, o professor continua vendo o resto.
        assert _get(client, prof_auth_headers, "distribuicao", **PERIODO, metrica="casos", dimensao="area").status_code == 200

    @pytest.mark.parametrize(
        "rota,params",
        [
            ("serie", {"metrica": "usuarios"}),
            ("serie", {"metrica": "casos", "granularidade": "dia"}),
            ("serie", {"metrica": "casos", "data_inicio": "2031-02-01", "data_final": "2031-01-01"}),
            ("distribuicao", {"metrica": "orientacoes", "dimensao": "situacao"}),
            ("distribuicao", {"metrica": "casos", "dimensao": "autor"}),
            ("distribuicao", {"metrica": "processos", "dimensao": "area"}),
            ("distribuicao", {"metrica": "orientacoes", "dimensao": "area", "estagiario": "1"}),
            ("distribuicao", {"metrica": "casos", "dimensao": "area", "orientador": "abc"}),
            ("distribuicao", {"metrica": "casos", "dimensao": "area", "sexo": "X"}),
            ("distribuicao", {"metrica": "usuarios", "dimensao": "urole", "sexo": "F"}),
            ("carga", {"papel": "professor"}),
            ("carga", {"papel": "orientador", "estagiario": "abc"}),
        ],
    )
    def test_parametros_invalidos(self, client, auth_headers, rota, params):
        assert _get(client, auth_headers, rota, **{**PERIODO, **params}).status_code == 400

    def test_sem_periodo(self, client, auth_headers):
        assert _get(client, auth_headers, "serie", metrica="casos").status_code == 400


class TestSerie:
    def test_meses_vazios_e_virada_em_brasilia(self, client, app, auth_headers):
        # 01/02 01:00 UTC ainda é 31/01 em Brasília.
        _caso(app, data=datetime(2031, 2, 1, 1))
        _caso(app, data=brasilia_para_utc(datetime(2031, 3, 10, 12)))
        data = _ok(
            client, auth_headers, "serie", metrica="casos",
            data_inicio="2031-01-15", data_final="2031-04-02",
        )
        assert [(i["periodo"], i["quantidade"]) for i in data["itens"]] == [
            ("2031-01", 1), ("2031-02", 0), ("2031-03", 1), ("2031-04", 0),
        ]
        assert data["total"] == 2

    def test_ano_inclui_o_ano_final_parcial(self, client, app, auth_headers):
        _caso(app, data=datetime(2032, 1, 10, 12))
        data = _ok(
            client, auth_headers, "serie", metrica="casos", granularidade="ano",
            data_inicio="2030-06-01", data_final="2032-02-01",
        )
        assert [(i["periodo"], i["quantidade"]) for i in data["itens"]] == [
            ("2030", 0), ("2031", 0), ("2032", 1),
        ]

    def test_atendidos_conta_pessoa_uma_vez(self, client, app, auth_headers):
        p1, p2 = _pessoa(app), _pessoa(app)
        _caso(app, pessoas=[p1, p2])
        _orientacao(app, pessoas=[p1])
        _orientacao(app, pessoas=[p1], data=datetime(2031, 8, 1, 12))
        data = _ok(client, auth_headers, "serie", metrica="atendidos", granularidade="ano")
        assert data["itens"] == [{"periodo": "2031", "quantidade": 2, "suprimido": False, "complementar": False}]
        assert data["total"] == 2

    def test_orientacoes_ignoram_excluidas_e_fora_do_periodo(self, client, app, auth_headers):
        _orientacao(app)
        _orientacao(app, status=0)
        _orientacao(app, data=datetime(2030, 6, 1))
        assert _ok(client, auth_headers, "serie", metrica="orientacoes")["total"] == 1


class TestDistribuicao:
    def test_mediacao_conta_como_area_propria(self, client, app, auth_headers):
        _caso(app, area_direito="mediacao")
        _caso(app, area_direito="mediacao")
        _caso(app, area_direito="civel")
        _orientacao(app, area_direito="mediacao")

        assert _dist(client, auth_headers, "casos", "area")[0] == {"mediacao": 2, "civel": 1}
        assert _dist(client, auth_headers, "orientacoes", "area")[0] == {"mediacao": 1}

    def test_area_situacao_e_subarea(self, client, app, auth_headers):
        _caso(app, area_direito="todas", situacao_deferimento="deferido")
        _caso(app, area_direito="civel", sub_area="familia", situacao_deferimento="ativo")
        _caso(app, area_direito="civel", situacao_deferimento="qualquer")
        _caso(app, status=False)

        assert _dist(client, auth_headers, "casos", "area")[0] == {"outra": 1, "civel": 2}
        assert _dist(client, auth_headers, "casos", "situacao")[0] == {"ativo": 2, "outra": 1}
        assert _dist(client, auth_headers, "casos", "sub_area")[0] == {
            "nao_informada": 2, "familia": 1,
        }
        filtrado, data = _dist(
            client, auth_headers, "casos", "area", areas="civel", sub_areas="familia"
        )
        assert filtrado == {"civel": 1}
        assert data["total"] == 1

    def test_autor_desconhecido(self, client, app, auth_headers):
        autor = _usuario(app, "ind-autor@gl.com", "orient")
        _orientacao(app, id_usuario=autor)
        _orientacao(app)
        dist, data = _dist(client, auth_headers, "orientacoes", "autor")
        assert dist == {str(autor): 1, "desconhecido": 1}
        rotulos = {i["chave"]: i.get("rotulo") for i in data["itens"]}
        assert rotulos == {str(autor): "ind-autor@gl.com", "desconhecido": None}

    def test_unidade_no_modo_todas(self, client, app, auth_headers):
        _caso(app)
        _caso(app, unidade_id=UNIDADE_NL)
        _caso(app, unidade_id=UNIDADE_NL)
        todas = {**auth_headers, "X-Unidade-Id": "todas"}
        dist, data = _dist(client, todas, "casos", "unidade")
        assert dist == {str(UNIDADE_NL): 2, str(UNIDADE_BH): 1}
        assert {i["rotulo"] for i in data["itens"]} >= {"Belo Horizonte"}
        assert _dist(client, auth_headers, "casos", "unidade")[0] == {str(UNIDADE_BH): 1}

    def test_equipe_por_papel(self, client, app, auth_headers, auth_headers_nl):
        antes = _dist(client, auth_headers, "usuarios", "urole")[0]
        antes_nl = _dist(client, auth_headers_nl, "usuarios", "urole")[0]
        _usuario(app, "ind-equipe-1@gl.com", "colab_proj")
        _usuario(app, "ind-equipe-2@gl.com", "colab_proj", status=False)
        depois = _dist(client, auth_headers, "usuarios", "urole")[0]
        assert depois.get("colab_proj", 0) == antes.get("colab_proj", 0) + 1
        assert _dist(client, auth_headers_nl, "usuarios", "urole")[0] == antes_nl

    def test_filtro_de_pessoa_em_casos(self, client, app, auth_headers):
        estag = _usuario(app, "ind-filtro-estag@gl.com")
        colab = _usuario(app, "ind-filtro-colab@gl.com", "colab_ext")
        _caso(app, id_estagiario=estag, id_colaborador=colab)
        _caso(app, id_estagiario=estag)
        _caso(app)
        assert _dist(client, auth_headers, "casos", "area", estagiario=estag)[1]["total"] == 2
        assert _dist(client, auth_headers, "casos", "area", colaborador=colab)[1]["total"] == 1


def _cinco(app, **ficha):
    """Cinco pessoas com a mesma ficha, cada uma num caso: escapa da supressão."""
    return [_caso(app, pessoas=[_pessoa(app, ficha=ficha)]) for _ in range(5)]


class TestPerfil:
    def test_suprime_de_1_a_4_e_total_exato(self, client, app, auth_headers):
        _cinco(app, sexo="F")
        _cinco(app, raca="branca")
        _caso(app, pessoas=[_pessoa(app, ficha={"sexo": "M", "raca": "preta"})])
        _caso(app, pessoas=[_pessoa(app, ficha={"sexo": "M", "raca": "preta"})])
        _caso(app, pessoas=[_pessoa(app)])
        dist, data = _dist(client, auth_headers, "casos", "sexo")
        assert dist == {"F": 10, "M": None, "sem_ficha": None}
        assert [i["suprimido"] for i in data["itens"]] == [False, True, True]
        assert data["total"] == 13

    def test_primarias_todas_1_exigem_complementar(self, client, app, auth_headers):
        # M=1 e sem ficha=1: total menos F revelaria que as duas valem 1.
        _cinco(app, sexo="F")
        _caso(app, pessoas=[_pessoa(app, ficha={"sexo": "M"})])
        _caso(app, pessoas=[_pessoa(app)])
        dist, data = _dist(client, auth_headers, "casos", "sexo")
        assert dist == {"F": None, "M": None, "sem_ficha": None}
        assert [i["complementar"] for i in data["itens"]] == [True, False, False]
        assert data["total"] == 7

    def test_uma_suprimida_esconde_a_menor_visivel(self, client, app, auth_headers):
        """Relatório do PR #469: total 10, F=6 e M "< 5" deixavam inferir M=4."""
        for _ in range(6):
            _caso(app, pessoas=[_pessoa(app, ficha={"sexo": "F"})])
        for _ in range(4):
            _caso(app, pessoas=[_pessoa(app, ficha={"sexo": "M"})])
        dist, data = _dist(client, auth_headers, "casos", "sexo")
        assert dist == {"F": None, "M": None}
        assert {i["chave"]: i["complementar"] for i in data["itens"]} == {"F": True, "M": False}
        assert data["total"] == 10

    def test_unica_categoria_suprimida_esconde_o_total(self, client, app, auth_headers):
        """Relatório do PR #469: filtro Cível/BH com 4 pessoas publicava total 4."""
        for _ in range(4):
            _caso(app, area_direito="civel", pessoas=[_pessoa(app, ficha={"raca": "parda"})])
        _cinco(app, raca="branca")  # Outra área: fica fora do filtro.
        _, data = _dist(client, auth_headers, "casos", "raca", areas="civel")
        assert data["itens"] == [
            {"chave": "parda", "quantidade": None, "suprimido": True, "complementar": False}
        ]
        assert data["total"] is None
        serie = _ok(client, auth_headers, "serie", metrica="casos", areas="civel", raca="parda")
        assert serie["total"] is None
        assert all(i["quantidade"] in (0, None) for i in serie["itens"])

    def test_valor_fora_do_vocabulario_vira_outra(self, client, app, auth_headers):
        _cinco(app, raca="verde")
        assert _dist(client, auth_headers, "casos", "raca")[0] == {"outra": 5}

    def test_ficha_duplicada_conta_a_pessoa_uma_vez(self, client, app, auth_headers):
        for _ in range(5):
            pessoa = _pessoa(app, fichas=[{"sexo": "M"}, {"sexo": "F"}])
            _caso(app, pessoas=[pessoa])
        # Vale a ficha de maior id.
        dist, data = _dist(client, auth_headers, "casos", "sexo")
        assert dist == {"F": 5}
        assert data["total"] == 5

    def test_caso_com_varios_assistidos_conta_pessoas(self, client, app, auth_headers):
        pessoas = [_pessoa(app, ficha={"sexo": "F"}) for _ in range(6)]
        _caso(app, pessoas=pessoas[:3])
        _caso(app, pessoas=pessoas[3:])
        _orientacao(app, pessoas=pessoas)  # Outra métrica: não conta aqui.
        dist, _ = _dist(client, auth_headers, "casos", "sexo")
        assert dist == {"F": 6}

    def test_faixas_de_renda(self, client, app, auth_headers):
        meio_sm = SM / 2
        casos_por_faixa = {
            "ate_meio_sm": {"renda_familiar": meio_sm * 2, "qtd_pessoas_moradia": 2},
            "meio_a_1_sm": {"renda_familiar": meio_sm + Decimal("0.01")},
            "1_a_2_sm": {"renda_familiar": SM * 2},
            "2_a_3_sm": {"renda_familiar": SM * 3},
            "acima_3_sm": {"renda_familiar": SM * 3 + 1},
            "sem_renda": {"renda_familiar": 0, "qtd_pessoas_moradia": 3},
            "nao_informado": {"renda_familiar": 0, "qtd_pessoas_moradia": 0},
        }
        for ficha in casos_por_faixa.values():
            _cinco(app, **ficha)
        _cinco(app, renda_familiar=900, qtd_pessoas_moradia=0)  # Também não informado.
        for _ in range(5):
            _caso(app, pessoas=[_pessoa(app)])
        # Pessoa jurídica fica fora do recorte de renda (CNPJ ou ficha de PJ).
        _caso(app, pessoas=[_pessoa(app, ficha={}, cnpj="12.345.678/0001-90")])
        _caso(app, pessoas=[_pessoa(app, ficha={"pj": True})])

        dist, data = _dist(client, auth_headers, "casos", "faixa_renda")
        esperado = {f: 5 for f in casos_por_faixa} | {"nao_informado": 10, "sem_ficha": 5}
        assert dist == esperado
        assert [i["chave"] for i in data["itens"]] == [
            "ate_meio_sm", "meio_a_1_sm", "1_a_2_sm", "2_a_3_sm", "acima_3_sm",
            "sem_renda", "nao_informado", "sem_ficha",
        ]
        assert data["total"] == 45

    def test_filtro_de_perfil_em_casos_e_atendidos(self, client, app, auth_headers):
        for _ in range(5):
            _caso(app, pessoas=[_pessoa(app, ficha={"sexo": "F"}), _pessoa(app, ficha={"sexo": "M"})])
        _caso(app, pessoas=[_pessoa(app, ficha={"sexo": "M"})])

        casos_f = _dist(client, auth_headers, "casos", "area", sexo="F")[1]
        assert casos_f["total"] == 5
        assert casos_f["itens"] == [{"chave": "penal", "quantidade": 5, "suprimido": False, "complementar": False}]
        assert _ok(client, auth_headers, "serie", metrica="atendidos", sexo="M")["total"] == 6
        # O total é exato mesmo com filtro de perfil; as células pequenas não.
        so_m = _ok(client, auth_headers, "serie", metrica="casos", sexo="M", granularidade="ano")
        assert so_m["total"] == 6
        _caso(app, pessoas=[_pessoa(app, ficha={"sexo": "O"})])
        so_o = _dist(client, auth_headers, "casos", "area", sexo="O")[1]
        assert so_o["itens"] == [
            {"chave": "penal", "quantidade": None, "suprimido": True, "complementar": False}
        ]
        assert so_o["total"] is None

    def test_atendidos_por_perfil_inclui_orientacoes(self, client, app, auth_headers):
        pessoas = [_pessoa(app) for _ in range(5)]
        for pessoa in pessoas:
            _orientacao(app, pessoas=[pessoa])
        assert _dist(client, auth_headers, "orientacoes", "sexo")[0] == {"sem_ficha": 5}
        assert _dist(client, auth_headers, "atendidos", "sexo")[0] == {"sem_ficha": 5}


AREA = "ind_area"


class TestCarga:
    def test_orientador(self, client, app, auth_headers):
        orient = _usuario(app, "ind-carga-o@gl.com", "orient")
        prof_zero = _usuario(app, "ind-carga-prof@gl.com", "prof")
        inativo = _usuario(app, "ind-carga-inativo@gl.com", "orient", status=False)
        _caso(app, area_direito=AREA, id_orientador=orient)
        _caso(app, area_direito=AREA, id_orientador=orient, situacao_deferimento="aguardando_deferimento")
        _caso(app, area_direito=AREA, id_orientador=orient, situacao_deferimento="arquivado")
        _caso(app, area_direito=AREA, id_orientador=inativo)
        _caso(app, area_direito=AREA)

        data = _ok(client, auth_headers, "carga", papel="orientador", areas=AREA)
        linhas = {i["id_usuario"]: i for i in data["itens"]}
        assert (linhas[orient]["ativos"], linhas[orient]["aguardando"]) == (1, 1)
        assert linhas[prof_zero]["total"] == 0
        assert linhas[inativo]["disponivel"] is False
        assert data["sem_usuario"] == 1

    def test_colaborador_e_filtro_cruzado(self, client, app, auth_headers):
        colab = _usuario(app, "ind-carga-c@gl.com", "colab_proj")
        outro = _usuario(app, "ind-carga-c2@gl.com", "colab_ext")
        estag = _usuario(app, "ind-carga-e@gl.com")
        _caso(app, area_direito=AREA, id_colaborador=colab, id_estagiario=estag)
        _caso(app, area_direito=AREA, id_colaborador=colab)
        _caso(app, area_direito=AREA, id_colaborador=outro)

        data = _ok(client, auth_headers, "carga", papel="colaborador", estagiario=str(estag), areas=AREA)
        assert [(i["id_usuario"], i["total"]) for i in data["itens"]] == [(colab, 2)]
        assert data["sem_usuario"] is None

    def test_dashboard_continua_igual(self, client, app, auth_headers):
        estag = _usuario(app, "ind-carga-dash@gl.com")
        _caso(app, area_direito=AREA, id_estagiario=estag)
        dash = get_success_data(
            client.get("/api/relatorio/dashboard", headers=auth_headers, query_string=PERIODO)
        )
        carga = _ok(client, auth_headers, "carga", papel="estagiario")
        assert dash["carga"] == carga["itens"]
        assert dash["sem_estagiario"] == carga["sem_usuario"]


class TestIsolamento:
    def test_unidade_e_npj(self, client, app, auth_headers):
        admin_outro = "ind-admin@npjx.br"
        _usuario(app, admin_outro, "admin", tenant_id=TENANT_OUTRO)
        headers_outro = headers_para(client, admin_outro, SENHA, unidade=UNIDADE_OUTRO)
        orient_outro = _usuario(app, "ind-orient@npjx.br", "orient", tenant_id=TENANT_OUTRO)

        for _ in range(5):
            _caso(app, pessoas=[_pessoa(app, ficha={"sexo": "F"})], unidade_id=UNIDADE_NL)
            pessoa = _pessoa(app, ficha={"sexo": "M"}, tenant_id=TENANT_OUTRO, unidade_id=UNIDADE_OUTRO)
            _caso(
                app, pessoas=[pessoa], unidade_id=UNIDADE_OUTRO, tenant_id=TENANT_OUTRO,
                id_orientador=orient_outro, id_usuario_responsavel=orient_outro,
                id_criado_por=orient_outro, area_direito=AREA,
            )
            _orientacao(app, pessoas=[pessoa], unidade_id=UNIDADE_OUTRO, tenant_id=TENANT_OUTRO)

        for metrica in ("casos", "orientacoes", "atendidos"):
            assert _ok(client, auth_headers, "serie", metrica=metrica)["total"] == 0
            assert _dist(client, auth_headers, metrica, "sexo")[0] == {}
        todas = {**auth_headers, "X-Unidade-Id": "todas"}
        assert _dist(client, todas, "casos", "sexo")[0] == {"F": 5}
        assert _dist(client, todas, "atendidos", "unidade")[0] == {str(UNIDADE_NL): 5}
        carga = _ok(client, todas, "carga", papel="orientador")
        assert orient_outro not in {i["id_usuario"] for i in carga["itens"]}

        assert _dist(client, headers_outro, "casos", "sexo")[0] == {"M": 5}
        assert _ok(client, headers_outro, "serie", metrica="atendidos")["total"] == 5
        assert _dist(client, headers_outro, "casos", "unidade", )[0] == {str(UNIDADE_OUTRO): 5}
        carga_outro = _ok(client, headers_outro, "carga", papel="orientador", areas=AREA)
        assert [i["id_usuario"] for i in carga_outro["itens"] if i["total"]] == [orient_outro]
