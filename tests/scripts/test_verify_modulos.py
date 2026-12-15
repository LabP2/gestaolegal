"""Seletor do `make verify-alterados` (scripts/verify_modulos.py), sem git nem node."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "verify_modulos", Path(__file__).resolve().parents[2] / "scripts" / "verify_modulos.py"
)
vm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vm)

SPEC_FALSO = """const ajuda = 1;
test("dashboard: um", async () => {
  ajuda;
});

function helper() {}
for (const tela of ["casos", "djen"]) test(`Paginação simétrica: ${tela}`, async () => {
  helper();
});
"""
TESTES = [(2, "dashboard: um"), (7, "Paginação simétrica: casos"), (7, "Paginação simétrica: djen")]


def _diff(*hunks: str) -> str:
    return "".join(f"@@ -1,1 +{h} @@\n" for h in hunks)


def test_hunk_no_parametrizado_pega_todos_da_linha():
    assert vm.modulos_do_diff(_diff("8"), SPEC_FALSO, TESTES) == {"casos", "djen"}


def test_hunk_usa_a_extensao_inteira():
    # Começa no teste de dashboard e atravessa o helper: completo.
    assert vm.modulos_do_diff(_diff("3,4"), SPEC_FALSO, TESTES) is None
    assert vm.modulos_do_diff(_diff("2,3"), SPEC_FALSO, TESTES) == {"relatorios"}


def test_linha_fora_de_teste_pede_o_completo():
    assert vm.modulos_do_diff(_diff("6"), SPEC_FALSO, TESTES) is None
    assert vm.modulos_do_diff(_diff("1"), SPEC_FALSO, TESTES) is None


def test_describe_entra_no_titulo():
    lista = {
        "suites": [
            {
                "title": "frontend.spec.cjs",
                "specs": [{"line": 1, "title": "DJEN: a"}],
                "suites": [{"title": "Grupo", "specs": [{"line": 5, "title": "b"}], "suites": []}],
            }
        ]
    }
    assert vm.titulos_do_json(lista) == [(1, "DJEN: a"), (5, "Grupo b")]


def test_caminhos_compartilhados_vao_para_o_completo():
    for arq in [
        "gestaolegal/models/user.py",
        "gestaolegal/models/endereco.py",
        "gestaolegal/utils/tempo.py",
        "web/src/lib/components/unidade-selector.svelte",
        "web/src/lib/components/usuario-selector-dialog.svelte",
        "tests/api/djen_fixtures.py",
        "scripts/test_djen.py",
    ]:
        modulos, completo = vm.classificar({arq}, lambda: set())
        assert completo, arq


def test_renomeacao_conta_origem_e_destino():
    # alterados() pede o diff com --no-renames: os dois caminhos chegam aqui.
    modulos, completo = vm.classificar(
        {"gestaolegal/services/djen_service.py", "gestaolegal/services/caso_service.py"}, lambda: set()
    )
    assert modulos == {"djen", "casos"} and not completo


def test_modulo_simples():
    modulos, completo = vm.classificar({"gestaolegal/services/relatorio_service.py", "docs/x.md"}, lambda: set())
    assert modulos == {"relatorios"} and not completo
