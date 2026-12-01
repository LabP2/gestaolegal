from datetime import datetime

import pytest
from sqlalchemy import delete, insert, select

from gestaolegal.database.session import get_session
from gestaolegal.database.tables import casos, usuarios, usuarios_unidades
from gestaolegal.utils.request_context import sem_tenant
from gestaolegal.utils.tempo import agora_utc, brasilia_para_utc
from tests.api.conftest import (
    TENANT_OUTRO,
    UNIDADE_NL,
    UNIDADE_OUTRO,
    clean_tables,
    criar_usuario,
    get_success_data,
    headers_para,
)

SENHA = "senhateste123"
PERIODO = {"data_inicio": "2020-01-01", "data_final": "2099-12-31"}


@pytest.fixture(autouse=True)
def _reset(app):
    with app.app_context():
        clean_tables(
            "casos_atendidos",
            "casos",
            "atendido_xOrientacaoJuridica",
            "orientacao_juridica",
        )
    yield
    # Outros módulos comparam a lista inteira de usuários de um NPJ.
    with app.app_context(), sem_tenant("teste: limpeza dos usuários deste módulo"):
        session = get_session()
        ids = select(usuarios.c.id).where(usuarios.c.email.like("dash-%"))
        session.execute(
            delete(usuarios_unidades).where(usuarios_unidades.c.usuario_id.in_(ids))
        )
        session.execute(delete(usuarios).where(usuarios.c.email.like("dash-%")))
        session.commit()


def _caso(
    app,
    *,
    estagiario=None,
    orientador=None,
    situacao="ativo",
    area="penal",
    status=True,
    unidade_id=1,
    tenant_id=1,
    data_criacao=None,
):
    with app.app_context(), sem_tenant("teste: acesso direto ao banco"):
        session = get_session()
        session.execute(
            insert(casos).values(
                tenant_id=tenant_id,
                unidade_id=unidade_id,
                id_usuario_responsavel=1,
                id_criado_por=1,
                id_estagiario=estagiario,
                id_orientador=orientador,
                area_direito=area,
                situacao_deferimento=situacao,
                status=status,
                data_criacao=data_criacao or agora_utc(),
            )
        )
        session.commit()


def _usuario(app, email, urole="estag_direito", nome=None, status=True, tenant_id=1):
    with app.app_context():
        return criar_usuario(
            email, SENHA, urole, nome or email, status=status, tenant_id=tenant_id
        )


def _get(client, headers, **params):
    return client.get(
        "/api/relatorio/dashboard", headers=headers, query_string=params
    )


def _dashboard(client, headers, **params):
    resposta = _get(client, headers, **{**PERIODO, **params})
    assert resposta.status_code == 200, resposta.get_json()
    return get_success_data(resposta)


def _linha(data, id_usuario):
    """Linha da carga de um usuário; None quando ele não aparece."""
    linhas = [r for r in data["carga"] if r["id_usuario"] == id_usuario]
    assert len(linhas) <= 1
    return linhas[0] if linhas else None


def _ids(data):
    return [r["id_usuario"] for r in data["carga"]]


class TestAcesso:
    def test_papeis(
        self, client, app, auth_headers, prof_auth_headers, non_admin_auth_headers,
        estagiario_auth_headers,
    ):
        for headers in (auth_headers, prof_auth_headers, non_admin_auth_headers):
            assert _get(client, headers, **PERIODO).status_code == 200

        assert _get(client, estagiario_auth_headers, **PERIODO).status_code == 403
        for urole in ("colab_ext", "colab_proj"):
            email = f"dash-{urole}@gl.com"
            _usuario(app, email, urole)
            headers = headers_para(client, email, SENHA)
            assert _get(client, headers, **PERIODO).status_code == 403

    def test_parametros_invalidos(self, client, auth_headers):
        assert _get(client, auth_headers).status_code == 400
        for extra in (
            {"data_inicio": "01/01/2024"},
            {"data_inicio": "2024-02-01", "data_final": "2024-01-01"},
            {"estagiario": "abc"},
            {"orientador": "abc"},
        ):
            resposta = _get(client, auth_headers, **{**PERIODO, **extra})
            assert resposta.status_code == 400, extra


class TestCarga:
    def test_conta_so_casos_em_andamento(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-andamento@gl.com")
        for situacao in (
            "ativo", "ativo", "deferido", "aguardando_deferimento",
            "arquivado", "solucionado", "indeferido",
        ):
            _caso(app, estagiario=e1, situacao=situacao)
        _caso(app, estagiario=e1, status=False)

        linha = _linha(_dashboard(client, auth_headers), e1)
        assert (linha["ativos"], linha["aguardando"], linha["total"]) == (3, 1, 4)

    def test_ordena_por_total_e_nome(self, client, app, auth_headers):
        zeca = _usuario(app, "dash-ordem-z@gl.com", nome="Zeca Ordem")
        ana = _usuario(app, "dash-ordem-a@gl.com", nome="Ana Ordem")
        bia = _usuario(app, "dash-ordem-b@gl.com", nome="Bia Ordem")
        _caso(app, estagiario=zeca)
        _caso(app, estagiario=zeca)
        _caso(app, estagiario=bia)
        _caso(app, estagiario=ana)
        assert _ids(_dashboard(client, auth_headers))[:3] == [zeca, ana, bia]

    def test_estagiario_sem_caso_aparece_com_zero(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-zero@gl.com")
        linha = _linha(_dashboard(client, auth_headers), e1)
        assert linha["total"] == 0
        assert linha["disponivel"] is True

    def test_estagiario_inativo_com_caso_aparece(self, client, app, auth_headers):
        com_caso = _usuario(app, "dash-inativo@gl.com", status=False)
        sem_caso = _usuario(app, "dash-inativo-zero@gl.com", status=False)
        _caso(app, estagiario=com_caso)

        data = _dashboard(client, auth_headers)
        assert _linha(data, com_caso)["total"] == 1
        assert _linha(data, com_caso)["disponivel"] is False
        assert _linha(data, sem_caso) is None

    def test_estagiario_sem_vinculo_com_caso_aparece(
        self, client, app, auth_headers_nl
    ):
        e1 = _usuario(app, "dash-sem-vinculo@gl.com")
        _caso(app, estagiario=e1, unidade_id=UNIDADE_NL)
        linha = _linha(_dashboard(client, auth_headers_nl), e1)
        assert linha["total"] == 1
        assert linha["disponivel"] is False

    def test_sem_estagiario(self, client, app, auth_headers):
        _caso(app)
        _caso(app)
        assert _dashboard(client, auth_headers)["sem_estagiario"] == 2

    def test_homonimos_nao_se_somam(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-homonimo1@gl.com", nome="Nome Igual")
        e2 = _usuario(app, "dash-homonimo2@gl.com", nome="Nome Igual")
        _caso(app, estagiario=e1)
        _caso(app, estagiario=e2)
        data = _dashboard(client, auth_headers)
        assert _linha(data, e1)["total"] == 1
        assert _linha(data, e2)["total"] == 1


class TestFiltros:
    def test_filtro_orientador_mantem_carga_total(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-fo-e1@gl.com")
        e2 = _usuario(app, "dash-fo-e2@gl.com")
        o1 = _usuario(app, "dash-fo-o1@gl.com", "orient")
        o2 = _usuario(app, "dash-fo-o2@gl.com", "orient")
        _caso(app, estagiario=e1, orientador=o1)
        _caso(app, estagiario=e1, orientador=o2)
        _caso(app, estagiario=e1, orientador=o2)
        _caso(app, estagiario=e2, orientador=o2)
        _caso(app, orientador=o1)

        data = _dashboard(client, auth_headers, orientador=o1)
        assert _ids(data) == [e1]
        assert _linha(data, e1)["total"] == 3
        assert data["sem_estagiario"] is None

    def test_filtro_orientador_independe_da_area(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-foa-e1@gl.com")
        o1 = _usuario(app, "dash-foa-o1@gl.com", "orient")
        o2 = _usuario(app, "dash-foa-o2@gl.com", "orient")
        _caso(app, estagiario=e1, orientador=o1, area="penal")
        _caso(app, estagiario=e1, orientador=o2, area="civel")

        data = _dashboard(client, auth_headers, orientador=o1, areas="civel")
        assert _ids(data) == [e1]
        assert _linha(data, e1)["total"] == 1

    def test_filtro_estagiario(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-fe-e1@gl.com")
        e2 = _usuario(app, "dash-fe-e2@gl.com")
        _caso(app, estagiario=e1)
        _caso(app, estagiario=e2)
        _caso(app)

        data = _dashboard(client, auth_headers, estagiario=e1)
        assert _ids(data) == [e1]
        assert data["sem_estagiario"] is None

    def test_orientador_e_estagiario_fazem_intersecao(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-int-e1@gl.com")
        e2 = _usuario(app, "dash-int-e2@gl.com")
        o1 = _usuario(app, "dash-int-o1@gl.com", "orient")
        _caso(app, estagiario=e1, orientador=o1)
        _caso(app, estagiario=e2)
        assert _ids(_dashboard(client, auth_headers, orientador=o1, estagiario=e1)) == [e1]
        assert _ids(_dashboard(client, auth_headers, orientador=o1, estagiario=e2)) == []

    def test_filtro_area_corta_carga_e_totais(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-area-e1@gl.com")
        _caso(app, estagiario=e1, area="penal")
        _caso(app, estagiario=e1, area="civel")
        _caso(app, area="civel")

        data = _dashboard(client, auth_headers, areas="penal")
        assert _linha(data, e1)["total"] == 1
        assert data["sem_estagiario"] == 0
        assert data["totais"]["casos"] == 1
        assert data["casos_por_area"] == [{"area_direito": "penal", "quantidade": 1}]

    def test_filtro_de_pessoa_nao_muda_totais(
        self, client, app, auth_headers, sample_orientacao_data
    ):
        e1 = _usuario(app, "dash-pessoa-e1@gl.com")
        _caso(app, estagiario=e1)
        _caso(app, area="civel")
        criada = client.post(
            "/api/orientacao_juridica/", json=sample_orientacao_data, headers=auth_headers
        )
        assert criada.status_code == 201

        sem_filtro = _dashboard(client, auth_headers)
        com_filtro = _dashboard(client, auth_headers, estagiario=e1)
        assert sem_filtro["totais"]["casos"] == 2
        assert sem_filtro["totais"]["orientacoes"] == 1
        for chave in ("totais", "casos_por_area", "orientacoes_por_area"):
            assert com_filtro[chave] == sem_filtro[chave]

    def test_periodo_nao_corta_carga(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-periodo-e1@gl.com")
        _caso(app, estagiario=e1, data_criacao=datetime(2024, 5, 10, 12))
        data = _dashboard(
            client, auth_headers, data_inicio="2025-01-01", data_final="2025-12-31"
        )
        assert _linha(data, e1)["total"] == 1
        assert data["totais"]["casos"] == 0

    def test_ultimo_dia_em_brasilia(self, client, app, auth_headers):
        _caso(app, data_criacao=brasilia_para_utc(datetime(2024, 3, 30, 22)))
        data = _dashboard(
            client, auth_headers, data_inicio="2024-03-01", data_final="2024-03-30"
        )
        assert data["totais"]["casos"] == 1

    def test_opcoes_ignoram_filtros(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-op-e1@gl.com")
        e2 = _usuario(app, "dash-op-e2@gl.com")
        o2 = _usuario(app, "dash-op-o2@gl.com", "orient")
        _caso(app, estagiario=e1)
        _caso(app, estagiario=e2, orientador=o2, area="civel")

        opcoes = _dashboard(client, auth_headers, estagiario=e1, areas="penal")["opcoes"]
        assert {e1, e2} <= {o["id"] for o in opcoes["estagiarios"]}
        assert [o["id"] for o in opcoes["orientadores"]] == [o2]


class TestIsolamento:
    def test_unidade_isolada(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-unidade-e1@gl.com")
        _caso(app, estagiario=e1, unidade_id=UNIDADE_NL)
        _caso(app, unidade_id=UNIDADE_NL)

        data = _dashboard(client, auth_headers)
        assert _linha(data, e1)["total"] == 0
        assert data["sem_estagiario"] == 0
        assert data["totais"]["casos"] == 0

    def test_npj_isolado(self, client, app, auth_headers):
        e1 = _usuario(app, "dash-npj-daj@gl.com")
        e2 = _usuario(app, "dash-npj-outro@npjx.br", tenant_id=TENANT_OUTRO)
        admin_outro = "dash-npj-admin@npjx.br"
        _usuario(app, admin_outro, "admin", tenant_id=TENANT_OUTRO)
        _caso(app, estagiario=e1)
        _caso(app, estagiario=e2, unidade_id=UNIDADE_OUTRO, tenant_id=TENANT_OUTRO)
        headers_outro = headers_para(client, admin_outro, SENHA, unidade=UNIDADE_OUTRO)

        daj = _dashboard(client, auth_headers)
        outro = _dashboard(client, headers_outro)
        assert (_linha(daj, e1)["total"], _linha(daj, e2)) == (1, None)
        assert (_linha(outro, e2)["total"], _linha(outro, e1)) == (1, None)
        assert daj["totais"]["casos"] == outro["totais"]["casos"] == 1
        assert {o["id"] for o in daj["opcoes"]["estagiarios"]}.isdisjoint({e2})

    def test_usuarios_ativos_da_unidade(
        self, client, app, auth_headers, auth_headers_nl
    ):
        def ativos(headers):
            return _dashboard(client, headers)["totais"]["usuarios_ativos"]

        bh, nl = ativos(auth_headers), ativos(auth_headers_nl)
        _usuario(app, "dash-ativos-1@gl.com", "colab_proj")
        _usuario(app, "dash-ativos-2@gl.com", "colab_proj", status=False)
        assert ativos(auth_headers) == bh + 1
        assert ativos(auth_headers_nl) == nl
