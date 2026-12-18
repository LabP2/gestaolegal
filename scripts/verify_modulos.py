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
        "navegador": r"dashboard:|relatorios:",
    },
    "usuarios": {
        "caminhos": r"user|usuario|unidade|auth|password|plataforma|notifica|login|senha|termos",
        "navegador": (
            r"usuários?:|usuário (mantém|antigo)|editar e recarregar usuário|edição de usuário|perfil comum|"
            r"#326 usuário|escolher-unidade|todas guardado|todas: tela|sino:|notificacoes\.ts|etapa 2: datas"
        ),
    },
    "documentos": {
        "caminhos": r"documento|instalar_modelo",
        "navegador": r"documentos:",
    },
    # Testes transversais (tenant, ambiente, scripts de seed/reset, config).
    "nucleo": {
        "caminhos": (
            r"tenant|jwt|request_context|transaction|static_block|ambiente|tempo|mail|search|referencias|"
            r"todas_unidades|tests/config/|fk_composta|seed|reset_demo|producao|verify_modulos"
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
    r"^gestaolegal/models/(base_model|__init__|user|endereco)\.py$",  # user/endereco compõem os demais
    r"^migrations/",
    r"^gestaolegal/utils/",  # decorators, JWT, request_context, tempo, cpf...
    r"^gestaolegal/controllers/auth_controller\.py$",
    r"^gestaolegal/repositories/(repository|tenant_repository)\.py$",
    r"^gestaolegal/(__init__|config|handlers|exceptions|cli)\.py$",
    r"^gestaolegal/common/",
    r"^(pyproject\.toml|uv\.lock|Makefile)$",
    r"^web/package(-lock)?\.json$",
    r"^\.github/|Dockerfile|^docker-compose|^scripts/verify_modulos\.py$",
    r"^tests/(.*/)?(?!test_)[^/]+\.py$|^tests/fixtures/",  # conftest e helpers de teste
    r"^(?!tests/)(.*/)?test_[^/]*\.py$",  # pytest só coleta tests/: teste fora dali não roda
    r"^web/src/lib/[^/]+\.ts$",  # api-client, navegacao, utils...
    r"^web/src/lib/components/[^/]+\.svelte$",  # componentes do topo: layout, menus, seletores reusados
    r"^web/src/lib/(stores|hooks|server|components/(ui|forms)|forms/[^/]+$)",
    r"^web/src/lib/(utils|constants)/",
    r"^web/src/lib/types/(index|api-response|paginated|user|unidade|endereco|tenant|ambiente)\.ts$",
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
    """(linha, título) de cada teste do spec, na ordem do arquivo.

    O título inclui os `describe` (separados por espaço), como no `--grep`.
    """
    return titulos_do_json(json.loads(sh(["npx", "playwright", "test", "--list", "--reporter=json"], RAIZ / "web", saida=True)))


def titulos_do_json(lista: dict) -> list[tuple[int, str]]:
    def percorrer(suite: dict, prefixo: list[str]) -> list[tuple[int, str]]:
        return [(s["line"], " ".join([*prefixo, s["title"]])) for s in suite.get("specs", [])] + [
            t for filha in suite.get("suites", []) for t in percorrer(filha, [*prefixo, filha["title"]])
        ]

    # A suíte de topo é o arquivo; o título dela não entra (o grep já o fixa).
    return sorted(t for arquivo in lista["suites"] for t in percorrer(arquivo, []))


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


def corpos_dos_testes(linhas: list[str], testes: list[tuple[int, str]]) -> dict[int, int]:
    """Início -> fim de cada teste: o primeiro `});` com o recuo da linha de abertura."""
    corpos = {}
    for inicio in sorted({n for n, _ in testes}):
        recuo = re.escape(re.match(r"\s*", linhas[inicio - 1]).group(0))
        fim = next((j for j in range(inicio, len(linhas) + 1) if re.match(recuo + r"\}\)\)?;?\s*$", linhas[j - 1])), None)
        if fim is None:
            return {}
        corpos[inicio] = fim
    return corpos


def modulos_do_spec(base: str, testes: list[tuple[int, str]]) -> set[str] | None:
    diff = sh(["git", "diff", "-U0", "--no-renames", base, "--", SPEC], saida=True)
    return modulos_do_diff(diff, (RAIZ / SPEC).read_text(), testes)


def modulos_do_diff(diff: str, texto: str, testes: list[tuple[int, str]]) -> set[str] | None:
    """Módulos dos testes do spec tocados pelo diff (`git diff -U0`).

    None (verificação completa) se alguma linha alterada cair fora do corpo de um
    teste: helpers e dados podem servir a qualquer teste do arquivo.
    """
    if not testes:
        return None
    corpos = corpos_dos_testes(texto.split("\n"), testes)
    if not corpos:
        return None
    titulos = set()
    for m in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", diff, re.M):
        inicio, qtd = int(m.group(1)), int(m.group(2) or 1)
        # Remoção pura (qtd 0) acontece entre as linhas `inicio` e `inicio + 1`.
        for n in range(inicio, inicio + max(qtd, 1)):
            dono = [i for i, f in corpos.items() if i <= n <= f]
            if not dono:
                return None
            titulos |= {t for i, t in testes if i == dono[0]}  # parametrizados dividem a linha
    return {m for t in titulos for m in MODULOS if casa_navegador(m, t)}


def classificar(arquivos: set[str], modulos_spec) -> tuple[set[str], list[str]]:
    """Módulos dos arquivos alterados e, se houver, os motivos para o completo."""
    modulos: set[str] = set()
    completo = []
    for arq in sorted(arquivos):
        if re.search(IGNORADOS, arq):
            continue
        if any(re.search(p, arq) for p in COMPARTILHADO):
            completo.append(f"{arq} (compartilhado)")
            continue
        if arq == SPEC:
            do_spec = modulos_spec()
            if do_spec is None:
                completo.append(f"{arq} (fora do corpo de um teste)")
            modulos |= do_spec or set()
            continue
        deste = {m for m, d in MODULOS.items() if re.search(d["caminhos"], arq)}
        if not deste:
            completo.append(f"{arq} (sem módulo)")
        modulos |= deste
    return modulos, completo


def alterados(testes: list[tuple[int, str]]) -> None:
    base = base_master()
    # --no-renames: renomeação vira remoção + criação, e os dois caminhos contam.
    arquivos = set(sh(["git", "diff", "--name-only", "-z", "--no-renames", base], saida=True).split("\0"))
    arquivos |= set(sh(["git", "ls-files", "-z", "--others", "--exclude-standard"], saida=True).split("\0"))
    arquivos.discard("")
    modulos, completo = classificar(arquivos, lambda: modulos_do_spec(base, testes))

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
