"""Corpos malformados nunca devem gravar indeferimentos ou histórico."""

import json
from typing import Any

from flask.testing import FlaskClient

from tests.api.conftest import get_success_data


def test_indeferir_lote_rejeita_tipos_invalidos_sem_gravar(
    client: FlaskClient,
    auth_headers: dict[str, str],
    sample_caso_data: dict[str, Any],
) -> None:
    criado = client.post("/api/caso/", json=sample_caso_data, headers=auth_headers)
    assert criado.status_code == 201
    caso_id = get_success_data(criado)["id"]
    url = f"/api/caso/{caso_id}"
    antes = client.get(url, headers=auth_headers).get_json()
    historico_antes = client.get(f"{url}/historico", headers=auth_headers).get_json()

    corpos = [None, [], "texto", 42, True]
    corpos += [
        {"ids": [caso_id], "justif_indeferimento": valor}
        for valor in (None, {}, {"texto": "motivo"}, [], ["motivo"], 0, 42, True, "", " \n\t")
    ]
    corpos += [
        {"ids": valor, "justif_indeferimento": "Motivo"}
        for valor in (None, [], "1", [True], [1.0], [str(caso_id)], [caso_id, None])
    ]
    corpos.append({"ids": [caso_id]})

    for corpo in corpos:
        resposta = client.post(
            "/api/caso/indeferir-lote",
            data=json.dumps(corpo),
            content_type="application/json",
            headers=auth_headers,
        )
        assert resposta.status_code == 400, corpo
        assert resposta.get_json()["success"] is False
        assert client.get(url, headers=auth_headers).get_json() == antes
        assert client.get(f"{url}/historico", headers=auth_headers).get_json() == historico_antes
