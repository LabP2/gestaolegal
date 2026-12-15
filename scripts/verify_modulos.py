"""Verificação local por módulo: `make verify-<módulo>` e `make verify-alterados`.

Este arquivo é o mapa único dos módulos. Cada módulo tem:
- `caminhos`: regex procurada no caminho do arquivo. Escolhe os testes de
  pytest do módulo (arquivos `tests/**/test_*.py` que casam) e, no
  `verify-alterados`, diz a que módulo pertence um arquivo alterado;
- `navegador`: regex do título dos testes de `tests/browser/frontend.spec.cjs`
  (ancorada no início do título), passada ao Playwright como `--grep`.

Um arquivo pode cair em mais de um módulo; os testes rodam em todos eles.
`make verify` (completo) não muda e continua sendo o portão antes do deploy.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SPEC = "tests/browser/frontend.spec.cjs"

MODULOS = {
    "djen": {
        "caminhos": r"djen|variacao_monitorada",
        "navegador": r"DJEN|djen-monitoramento:|Paginação simétrica: djen|403 preserva mensagem: A busca no DJEN|variações:",
    },
    "partes": {
        "caminhos": r"parte|variac",
        "navegador": r"partes:|tela Partes:|editar parte:|textos de partes|variações:",
    },
    "processos": {
        "caminhos": r"processo|etiqueta",
        "navegador": r"processo|lista de processos:|caso processos:|#326 F1",
    },
    "casos": {
        "caminhos": r"caso|evento|historico|lembrete|roteiro|deferimento|indeferir|ajustes_lista",
        "navegador": (
            r"casos?:|caso abas|caso \(#323\)|Meus Casos|editar e recarregar caso|evento:|#326 caso|#326 F2|"
            r"todas: (detalhe|lista)|Paginação simétrica: casos|perfil de contato|etapa 1: lote|etapa 2: seleção"
        ),
    },
    "atendidos": {
        "caminhos": r"atendid|assistid|endereco|dados_juridicos_pj|pessoa.juridica|selector\.cjs",
        "navegador": (
            r"atendidos:|editar e recarregar atendido|assistido:|parte sem triagem|cadastro legado preserva CPF|"
            r"novo atendido|edição:|#326 atendido|como conheceu|regressão existente|etapa 1: (CPF|PJ|mudar|mensagens)"
        ),
    },
    "plantao": {
        "caminhos": r"plantao|orientac|fila|presenca|assistencia|escala|registro",
        "navegador": (
            r"orientação|nova orientação|editar e recarregar (orientação|parceiro)|#326 (orientação|parceiro)|"
            r"modal de fila|390 px:"
        ),
    },
    "arquivos": {
        "caminhos": r"arquivo|anexo|antivirus|clamav|private_file|office|pasta",
        "navegador": r"arquivos|pastas|árvore|aba Arquivos|office:|antivirus|caso abas: subir e excluir arquivo|evento: exclui anexo",
    },
    "relatorios": {
        "caminhos": r"relatorio|dashboard|indicadores",
        "navegador": r"dashboard:",
    },
    "usuarios": {
        "caminhos": r"user|usuario|unidade|auth|password|plataforma|notifica|login|senha|termos",
        "navegador": (
            r"usuários?:|usuário (mantém|antigo)|editar e recarregar usuário|edição de usuário|perfil comum|"
            r"#326 usuário|escolher-unidade|todas guardado|todas: tela|sino:|notificacoes\.ts|etapa 2: datas"
        ),
    },
    # Testes transversais (tenant, ambiente, scripts de seed/reset, config).
    "nucleo": {
        "caminhos": (
            r"tenant|jwt|request_context|transaction|static_block|ambiente|tempo|mail|search|referencias|"
            r"todas_unidades|tests/config/|fk_composta|seed|reset_demo|producao"
        ),
        "navegador": (
            r"API:|valor legado|navegação SPA|403 preserva|#326 (descartar|sair|rascunho|F4)|helper voltar|"
            r"Sobre:|Aviso de demonstração|DJEN (na|fora da) demonstração|termos de uso"
        ),
    },
}

# Alteração aqui roda a verificação completa (vence o mapa dos módulos).
COMPARTILHADO = [
    r"^gestaolegal/database/",  # tables, sessão, guarda de tenant
    r"^gestaolegal/models/(base_model|__init__)\.py$",
    r"^migrations/",
    r"^gestaolegal/utils/(api_decorators|jwt_auth|request_context|api_response|error_handlers|dataclass_utils|json_encoder)\.py$",
    r"^gestaolegal/controllers/auth_controller\.py$",
    r"^gestaolegal/repositories/(repository|tenant_repository)\.py$",
    r"^gestaolegal/(__init__|config|handlers|exceptions|cli)\.py$",
    r"^gestaolegal/common/",
    r"^(pyproject\.toml|uv\.lock|Makefile)$",
    r"^web/package(-lock)?\.json$",
    r"^\.github/|Dockerfile|^docker-compose|^scripts/verify_modulos\.py$",
    r"^tests/(__init__|office_fixtures)\.py$|conftest\.py$",
    r"^web/src/lib/[^/]+\.ts$",  # api-client, navegacao, utils...
    r"^web/src/lib/(stores|hooks|server|components/(ui|forms)|forms/[^/]+$)",
    r"^web/src/lib/utils/(index|permissoes|rascunho|erros|rotas|object|date)\.ts$",
    r"^web/src/lib/types/(index|api-response|paginated)\.ts$",
    r"^web/src/(app\.|routes/(\(dashboard\)/)?\+layout)",
    r"^web/(svelte|vite|playwright)\.config|^web/tsconfig",
]

# Não pedem teste nenhum (além de lint e typecheck).
IGNORADOS = r"\.md$|^docs/|^assets/|^LICENSE$|^scripts/helton/|^\.claude/"


def sh(cmd: list[str], cwd: Path = RAIZ, saida: bool = False) -> str:
    print("+", " ".join(cmd), flush=True)
    if saida:
        return subprocess.run(cmd, cwd=cwd, check=True, text=True, capture_output=True).stdout
    subprocess.run(cmd, cwd=cwd, check=True)
    return ""


def testes_pytest() -> list[str]:
    return sorted(str(p.relative_to(RAIZ)) for p in (RAIZ / "tests").rglob("test_*.py"))


def testes_navegador() -> list[tuple[int, str]]:
    """(linha, título) de cada teste do spec, na ordem do arquivo."""
    lista = json.loads(sh(["npx", "playwright", "test", "--list", "--reporter=json"], RAIZ / "web", saida=True))
    specs = [s for suite in lista["suites"] for s in suite["specs"]]
    return sorted((s["line"], s["title"]) for s in specs)


def casa_navegador(modulo: str, titulo: str) -> bool:
    return re.match(f"(?:{MODULOS[modulo]['navegador']})", titulo) is not None


def checar_orfaos(titulos: list[str]) -> None:
    orfaos = [t for t in testes_pytest() if not any(re.search(m["caminhos"], t) for m in MODULOS.values())]
    orfaos += [f"{SPEC}: {t}" for t in titulos if not any(casa_navegador(m, t) for m in MODULOS)]
    if orfaos:
        sys.exit("Testes sem módulo; inclua-os em scripts/verify_modulos.py:\n  " + "\n  ".join(orfaos))


def lint_typecheck() -> None:
    sh(["npm", "run", "check"], RAIZ / "web")
    sh(["npm", "run", "lint"], RAIZ / "web")


def verificar_modulos(modulos: set[str]) -> None:
    testes = [t for t in testes_pytest() if any(re.search(MODULOS[m]["caminhos"], t) for m in modulos)]
    if testes:
        sh(["uv", "run", "--locked", "--extra", "extra", "pytest", *testes])
    grep = "|".join(f"(?:{MODULOS[m]['navegador']})" for m in sorted(modulos))
    sh(["npm", "test", "--", "--grep", rf"^ ?frontend\.spec\.cjs (?:{grep})"], RAIZ / "web")


def verificar_tudo() -> None:
    sh(["make", "verify"])
    sh(["npm", "test"], RAIZ / "web")


def base_master() -> str:
    ref = "origin/master" if sh(["git", "branch", "-r", "--list", "origin/master"], saida=True).strip() else "master"
    return sh(["git", "merge-base", ref, "HEAD"], saida=True).strip()


def modulos_do_spec(base: str, testes: list[tuple[int, str]]) -> set[str] | None:
    """Módulos dos testes do spec tocados pelo diff; None se tocou o topo (helpers comuns)."""
    diff = sh(["git", "diff", "-U0", base, "--", SPEC], saida=True)
    linhas = [int(m.group(1)) for m in re.finditer(r"^@@ -\S+ \+(\d+)", diff, re.M)]
    if not testes or any(n < testes[0][0] for n in linhas):
        return None
    titulos = set()
    for n in linhas:
        antes = [t for t in testes if t[0] <= n]
        depois = [t for t in testes if t[0] > n]
        # Linha entre testes pode ser de helper do teste seguinte: leva os dois.
        titulos |= {antes[-1][1]} | ({depois[0][1]} if depois else set())
    return {m for t in titulos for m in MODULOS if casa_navegador(m, t)}


def alterados(testes: list[tuple[int, str]]) -> None:
    base = base_master()
    arquivos = set(sh(["git", "diff", "--name-only", base], saida=True).split())
    arquivos |= set(sh(["git", "ls-files", "--others", "--exclude-standard"], saida=True).split())
    modulos: set[str] = set()
    completo = []
    for arq in sorted(arquivos):
        if re.search(IGNORADOS, arq):
            continue
        if any(re.search(p, arq) for p in COMPARTILHADO):
            completo.append(f"{arq} (compartilhado)")
            continue
        if arq == SPEC:
            do_spec = modulos_do_spec(base, testes)
            if do_spec is None:
                completo.append(f"{arq} (helpers do topo)")
            modulos |= do_spec or set()
            continue
        deste = {m for m, d in MODULOS.items() if re.search(d["caminhos"], arq)}
        if not deste:
            completo.append(f"{arq} (sem módulo)")
        modulos |= deste

    lint_typecheck()
    if completo:
        print("Verificação completa por causa de:\n  " + "\n  ".join(completo), flush=True)
        verificar_tudo()
    elif modulos:
        print("Módulos alterados: " + ", ".join(sorted(modulos)), flush=True)
        verificar_modulos(modulos)
    else:
        print("Nenhum módulo alterado; só lint e typecheck.")


def main() -> None:
    alvo = sys.argv[1] if len(sys.argv) > 1 else ""
    if alvo not in MODULOS and alvo != "alterados":
        sys.exit(f"Módulo desconhecido: {alvo!r}. Use um de: {', '.join(MODULOS)} ou alterados.")
    testes = testes_navegador()
    checar_orfaos([t for _, t in testes])
    try:
        if alvo == "alterados":
            alterados(testes)
        else:
            lint_typecheck()
            verificar_modulos({alvo})
    except subprocess.CalledProcessError as e:
        sys.exit(e.returncode)


if __name__ == "__main__":
    main()
