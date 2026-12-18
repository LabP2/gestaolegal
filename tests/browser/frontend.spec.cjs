// Regressões com dados sintéticos. Toda API é interceptada: nenhum banco real é alterado.
const { test, expect } = require("../../web/node_modules/@playwright/test");
const endereco = {
  logradouro: "Rua Teste",
  numero: "10",
  bairro: "Centro",
  cep: "30130-110",
  cidade: "Belo Horizonte",
  estado: "MG",
  complemento: "",
};
const unidades = [{ id: 1, nome: "Belo Horizonte", sigla: "BH", ativa: true }];
const user = {
  id: 1,
  nome: "Admin Teste",
  email: "admin@example.test",
  urole: "admin",
  status: true,
  unidades,
  rg: "123456",
  cpf: "529.982.247-25",
  sexo: "M",
  estado_civil: "solteiro",
  nascimento: "1990-01-15",
  profissao: "Advogado",
  celular: "(31) 99999-1111",
  endereco,
  data_entrada: "2020-01-15",
  bolsista: false,
  cert_atuacao_DAJ: "sim",
  tenant: { sigla: "ENS", djen_ativo: false },
};
const atendido = {
  id: 11,
  nome: "Pessoa Teste",
  cpf: "529.982.247-25",
  data_nascimento: "Mon, 15 Jan 1990 00:00:00 GMT",
  celular: "(31) 99999-1111",
  email: "pessoa@example.test",
  estado_civil: "solteiro",
  como_conheceu: "assist",
  procurou_outro_local: "nao",
  pj_constituida: "nao",
  endereco,
  status: 1,
};
// Usuários embutidos no caso chegam resumidos (#477).
const resumo = { id: user.id, nome: user.nome, urole: user.urole, email: user.email };
const caso = {
  id: 21,
  pode_editar_processos: true,
  descricao: "Descrição original",
  id_usuario_responsavel: 1,
  area_direito: "civel",
  situacao_deferimento: "deferido",
  clientes: [],
  status: true,
  unidade_id: 1,
  usuario_responsavel: resumo,
  arquivos: [],
  processos: [],
  data_criacao: "2026-01-01",
  criado_por: resumo,
};
const parceiro = {
  id: 31,
  nome: "Parceiro Teste",
  regiao: "norte",
  areas_atendidas: ["civel"],
  telefone: "(31) 3333-4444",
  email: "parceiro@example.test",
  endereco,
};
const orientacao = {
  id: 41,
  area_direito: "civel",
  sub_area: "familia",
  descricao: "Orientação original",
  atendidos: [],
};
const empty = { items: [], total: 0, total_pages: 0, page: 1 };
// Resposta paginada de GET /djen/monitoramentos, com os filtros que a API aceita.
function paginaMonitor(items, url) {
  const q = new URL(url).searchParams;
  const page = Number(q.get('page') || 1), per_page = Number(q.get('per_page') || 20);
  const conta = filtro => Object.fromEntries(['oab', 'parte', 'processo']
    .map(t => [t, items.filter(i => i.tipo === t && filtro(i)).length]));
  const lista = items.filter(i => (!q.get('tipo') || i.tipo === q.get('tipo'))
    && (q.get('ativo') !== 'true' || i.ativo));
  return { items: lista.slice((page - 1) * per_page, page * per_page), total: lista.length,
    page, per_page, totais: conta(() => true), ativos: conta(i => i.ativo) };
}
async function setup(page, overrides = {}) {
  const db = {
    user: structuredClone(user),
    atendido: structuredClone(atendido),
    caso: structuredClone(caso),
    parceiro: structuredClone(parceiro),
    orientacao: structuredClone(orientacao),
    ...overrides,
  };
  const writes = [];
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.context().addCookies([
    {
      name: "auth_token",
      value: "teste-sintetico",
      url: "http://127.0.0.1:5302",
    },
  ]);
  await page.addInitScript(() => localStorage.setItem("unidade_ativa", "1"));
  await page.route("**/api/**", async (route) => {
    const req = route.request(),
      path = new URL(req.url()).pathname.replace(/\/$/, "");
    const mapping = {
      "/api/user/1": "user",
      "/api/user/2": "user2",
      "/api/atendido/11": "atendido",
      "/api/caso/21": "caso",
      "/api/assistencia_judiciaria/31": "parceiro",
      "/api/orientacao_juridica/41": "orientacao",
    };
    const key = mapping[path];
    let data = empty;
    if (req.method() === "PUT") {
      const body = req.postDataJSON();
      writes.push({ path, body });
      if (overrides.failSave)
        return route.fulfill({
          status: 400,
          json: {
            success: false,
            error: { message: "Falha controlada ao salvar" },
          },
        });
      if (key) db[key] = { ...db[key], ...body };
    }
    if (key) data = db[key];
    else if (path === "/api/user/me") data = db.user;
    else if (path === "/api/user/opcoes") data = { items: [db.user] };
    else if (path === "/api/unidades") data = unidades;
    else if (path === "/api/ambiente") data = { demo: db.demo === true };
    else if (path.endsWith("/lembretes") || path.endsWith("/arquivos") || path.endsWith("/nomes"))
      data = [];
    await route.fulfill({ json: { success: true, data } });
  });
  await page.route("https://viacep.com.br/**", (r) =>
    r.fulfill({ json: { ...endereco, localidade: endereco.cidade, uf: "MG" } }),
  );
  return { db, writes, errors };
}
const scenarios = [
  {
    name: "caso legado",
    url: "/casos/21/editar",
    field: "descricao",
    value: "Caso revisado",
    key: "caso",
    rico: true,
  },
  {
    name: "parceiro",
    url: "/plantao/assistencias-judiciarias/31/editar",
    field: "nome",
    value: "Parceiro revisado",
    key: "parceiro",
  },
  {
    name: "atendido",
    url: "/plantao/atendidos-assistidos/11/editar",
    field: "nome",
    value: "Pessoa revisada",
    key: "atendido",
  },
  {
    name: "orientação",
    url: "/plantao/orientacoes-juridicas/41/editar",
    field: "descricao",
    value: "Orientação revisada",
    key: "orientacao",
    rico: true,
  },
  {
    name: "usuário",
    url: "/usuarios/1/editar",
    field: "nome",
    value: "Admin Revisado",
    key: "user",
  },
];
for (const s of scenarios)
  test(`editar e recarregar ${s.name}`, async ({ page }) => {
    const { db, writes, errors } = await setup(page);
    await page.goto(s.url);
    const field = page.locator(`[name="${s.field}"]`).first();
    await expect(field).toBeVisible();
    if (s.key === "caso")
      await expect(
        page.getByRole("combobox", { name: "Situação do Deferimento" }),
      ).toBeVisible();
    if (s.key === "atendido")
      await expect(page.locator("[name=data_nascimento]")).toHaveValue(
        "1990-01-15",
      );
    await field.fill(s.value);
    await page.locator("button[type=submit]").first().click();
    await expect.poll(() => writes.length).toBe(1);
    // Descrição rica: o editor grava HTML.
    expect(writes[0].body[s.field]).toBe(s.rico ? `<p>${s.value}</p>` : s.value);
    if (s.key === "caso")
      expect(writes[0].body.situacao_deferimento).toBe("ativo");
    if (s.key === "user") {
      expect(writes[0].body.unidade_ids).toEqual([1]);
      await expect(
        page.getByRole("button", { name: /AR Admin Revisado/ }),
      ).toBeVisible();
    }
    await expect(page).not.toHaveURL(/\/editar$/);
    await page.goto(s.url);
    if (s.rico)
      await expect(page.locator(`[name="${s.field}"]`).first()).toHaveText(s.value);
    else
      await expect(page.locator(`[name="${s.field}"]`).first()).toHaveValue(
        db[s.key][s.field],
      );
    expect(errors).toEqual([]);
  });
test("assistido: valores com centavos e ano do veículo no limite da coluna", async ({
  page,
}) => {
  // A API serializa Numeric como string; antes a edição abria com R$ 0,00.
  const assistido = {
    sexo: "F",
    profissao: "Costureira",
    raca: "parda",
    rg: "MG123",
    grau_instrucao: "medio_comp",
    salario: "1500.50",
    beneficio: "nao",
    contribui_inss: "sim",
    qtd_pessoas_moradia: 3,
    renda_familiar: "3200.00",
    participacao_renda: "principal",
    tipo_moradia: "alugada",
    possui_outros_imoveis: false,
    possui_veiculos: true,
    quantos_veiculos: 1,
    ano_veiculo: "2010",
    possui_veiculos_obs: "Fiat Uno",
    doenca_grave_familia: "sim",
    pessoa_doente: "pais",
    pessoa_doente_obs: "Diabetes",
    gastos_medicacao: "45.90",
  };
  const { writes, errors } = await setup(page, {
    atendido: { ...structuredClone(atendido), assistido },
  });
  const gravacoes = () => writes.filter((w) => w.path.endsWith("/assistido"));
  await page.goto("/plantao/atendidos-assistidos/11/editar");
  const salario = page.getByLabel("Salário (R$)");
  await expect(salario).toHaveValue(/1\.500,50/);
  await expect(page.getByLabel("Renda Familiar (R$)")).toHaveValue(/3\.200,00/);
  await expect(page.getByLabel("Gastos com Medicação (R$)")).toHaveValue(/45,90/);

  await salario.fill("");
  await salario.pressSequentially("250075");
  await expect(salario).toHaveValue(/2\.500,75/);

  const salvar = page.getByRole("button", { name: "Salvar Alterações" }).last();
  await page.locator("[name=ano_veiculo]").fill("2020, 2018");
  await salvar.click();
  await expect(page.getByText("Ano deve ter no máximo 5 caracteres")).toBeVisible();
  expect(gravacoes()).toHaveLength(0);

  await page.locator("[name=ano_veiculo]").fill("2019");
  await salvar.click();
  await expect.poll(() => gravacoes().length).toBe(1);
  expect(gravacoes()[0].body).toMatchObject({
    salario: 2500.75,
    renda_familiar: 3200,
    gastos_medicacao: 45.9,
    ano_veiculo: "2019",
  });
  expect(errors).toEqual([]);
});
test("parte sem triagem abre sem inventar CPF e exige preenchimento", async ({
  page,
}) => {
  const { writes } = await setup(page, {
    atendido: {
      ...atendido,
      cpf: null,
      celular: null,
      email: null,
      data_nascimento: null,
      estado_civil: null,
      como_conheceu: null,
      sem_triagem: true,
    },
  });
  await page.goto("/plantao/atendidos-assistidos/11/editar");
  await expect(page.locator("[name=nome]")).toHaveValue("Pessoa Teste");
  await expect(page.locator("[name=cpf]")).toHaveValue("");
  await page.locator("button[type=submit]").first().click();
  // CPF é opcional (#176, #365); o resto da triagem continua exigido.
  await expect(page.locator("[name=celular]")).toHaveAttribute("aria-invalid", "true");
  await expect(page.locator("[name=cpf]")).not.toHaveAttribute("aria-invalid", "true");
  // Após o erro, o foco fica no calendário da data de nascimento: clicar no campo antes.
  await page.locator("[name=cpf]").click();
  await page.locator("[name=cpf]").fill("12345678900");
  await page.locator("button[type=submit]").first().click();
  await expect(page.locator("[name=cpf]")).toHaveAttribute("aria-invalid", "true");
  expect(writes).toHaveLength(0);
});
async function setupListaUsuarios(page, falhar = false) {
  await setup(page);
  const outra = { ...structuredClone(user), id: 2, nome: "Outra Pessoa" };
  const chamadas = [];
  // Fora da comparação de `chamadas`: propriedade não enumerável.
  Object.defineProperty(chamadas, "datas", { value: [] });
  await page.route(/\/api\/user\/2(\/reativar)?(\?.*)?$/, (r) => {
    const url = new URL(r.request().url());
    chamadas.push(`${r.request().method()} ${url.pathname}`);
    chamadas.datas.push(url.searchParams.get("data_saida"));
    if (falhar)
      return r.fulfill({ status: 400, json: { success: false, error: { message: "Falha controlada" } } });
    outra.status = r.request().method() === "POST";
    return r.fulfill({ json: { success: true, data: null } });
  });
  await page.route(/\/api\/user\/?\?/, (r) => {
    const inativos = new URL(r.request().url()).searchParams.get("show_inactive") === "true";
    const items = outra.status || inativos ? [user, outra] : [user];
    return r.fulfill({ json: { success: true, data: { items, total: items.length, page: 1, per_page: 10, total_pages: 1 } } });
  });
  return chamadas;
}
for (const inativos of [false, true])
  test(`usuários: desativar e reativar pelo interruptor, com inativos ${inativos}`, async ({ page }) => {
    const chamadas = await setupListaUsuarios(page);
    await page.goto(`/usuarios?search=Outra&show_inactive=${inativos}&funcao=all`);
    const linha = page.getByRole("row", { name: /Outra Pessoa/ });
    const modal = page.getByRole("alertdialog");
    await linha.getByRole("switch").click();
    await expect(modal).toContainText("Desativar Outra Pessoa?");
    await modal.getByRole("button", { name: "Cancelar" }).click();
    await expect(linha.getByRole("switch")).toBeChecked();
    expect(chamadas).toEqual([]);

    await linha.getByRole("switch").click();
    await modal.getByRole("button", { name: "Desativar" }).click();
    await expect(page.locator("[data-sonner-toast]")).toContainText(["desativada"]);
    expect(chamadas).toEqual(["DELETE /api/user/2"]);
    // O modal sugere hoje como data de desligamento e a envia junto.
    expect(chamadas.datas[0]).toBe(new Date().toLocaleDateString("en-CA"));
    if (!inativos) return expect(linha).toHaveCount(0);
    await expect(linha.getByRole("switch")).not.toBeChecked();
    await expect(linha).toContainText("Inativo");

    await linha.getByRole("switch").click();
    await modal.getByRole("button", { name: "Reativar" }).click();
    await expect(linha.getByRole("switch")).toBeChecked();
    expect(chamadas[1]).toBe("POST /api/user/2/reativar");
  });
test("usuário antigo sem RG e sem bolsista abre editável; campos inválidos são nomeados", async ({ page }) => {
  const { writes } = await setup(page, { user: { ...user, rg: null, bolsista: null } });
  await page.goto("/usuarios/1/editar");
  await expect(page.locator("[name=rg]")).toHaveValue("");
  // Só o nome é apagado: RG vazio e bolsista sem dado não podem travar o envio.
  await page.locator("[name=nome]").fill("");
  await page.locator("button[type=submit]").click();
  const aviso = page.locator("[data-sonner-toast]").filter({ hasText: "Corrija os campos" });
  await expect(aviso).toHaveText(/^\s*Corrija os campos: Nome Completo\s*$/);
  await expect(page.locator("[name=nome]")).toBeFocused();
  expect(writes).toHaveLength(0);
});
test("usuário: nome acima de 60 caracteres é barrado na tela ao criar e ao editar", async ({ page }) => {
  const { writes } = await setup(page);
  const posts = [];
  page.on("request", (r) => r.method() === "POST" && r.url().includes("/api/user") && posts.push(r));
  for (const url of ["/usuarios/novo-usuario", "/usuarios/1/editar"]) {
    await page.goto(url);
    await page.locator("[name=nome]").fill("N".repeat(61));
    await page.locator("button[type=submit]").click();
    await expect(page.getByText("Nome deve ter no máximo 60 caracteres")).toBeVisible();
  }
  expect(writes).toHaveLength(0);
  expect(posts).toHaveLength(0);
  // 60 cabe na coluna e é enviado.
  await page.locator("[name=nome]").fill("N".repeat(60));
  await page.locator("button[type=submit]").click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body.nome).toBe("N".repeat(60));
});
test("perfil comum: /usuarios/eu/editar traz o endereço e salva por PUT /api/user/me", async ({ page }) => {
  const { writes, errors } = await setup(page, { user: { ...user, urole: "estag_direito" } });
  await page.goto("/usuarios/eu/editar");
  await expect(page.locator("[name=logradouro]")).toHaveValue(endereco.logradouro);
  await expect(page.locator("[name=cep]")).toHaveValue(endereco.cep);
  await page.locator("[name=nome]").fill("Estagiária Revisada");
  await page.locator("button[type=submit]").click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].path).toBe("/api/user/me");
  expect(writes[0].body.nome).toBe("Estagiária Revisada");
  expect(writes[0].body.logradouro).toBe(endereco.logradouro);
  await expect(page).not.toHaveURL(/\/editar$/);
  expect(errors).toEqual([]);
});
test("usuários: desativar sem data de desligamento não envia a data", async ({ page }) => {
  const chamadas = await setupListaUsuarios(page);
  await page.goto("/usuarios?search=Outra&show_inactive=true&funcao=all");
  const linha = page.getByRole("row", { name: /Outra Pessoa/ });
  const modal = page.getByRole("alertdialog");
  await linha.getByRole("switch").click();
  await modal.getByLabel("Deseja registrar a data de desligamento?").fill("");
  await modal.getByRole("button", { name: "Desativar" }).click();
  await expect(linha).toContainText("Inativo");
  expect(chamadas.datas).toEqual([null]);
  // Ao reativar não há o que perguntar.
  await linha.getByRole("switch").click();
  await expect(modal.getByLabel("Deseja registrar a data de desligamento?")).toHaveCount(0);
});
test("casos: admin indefere em massa com justificativa obrigatória", async ({ page }) => {
  await setup(page);
  const itens = [21, 22, 23].map((id) => ({ ...caso, id, situacao_deferimento: id === 23 ? "indeferido" : "ativo" }));
  const lotes = [];
  await page.route(/\/api\/caso\/indeferir-lote$/, (r) => {
    lotes.push(r.request().postDataJSON());
    return r.fulfill({ json: { success: true, data: { total: 2 } } });
  });
  await page.route(/\/api\/caso\/?\?/, (r) =>
    r.fulfill({ json: { success: true, data: { items: itens, total: 3, page: 1, per_page: 10, total_pages: 1 } } }),
  );
  await page.goto("/casos");
  // Caso já indeferido não tem o que selecionar.
  await expect(page.getByRole("checkbox", { name: /^Selecionar caso/ })).toHaveCount(2);
  await page.getByRole("checkbox", { name: "Selecionar caso 21" }).click();
  await expect(page).toHaveURL(/\/casos$/);
  await expect(page.getByText("1 caso selecionado")).toBeVisible();
  await page.getByRole("button", { name: "Marcar todos desta página" }).click();
  await expect(page.getByText("2 casos selecionados")).toBeVisible();
  await page.getByRole("button", { name: "Indeferir selecionados" }).click();
  const modal = page.getByRole("alertdialog");
  await expect(modal).toContainText("Indeferir 2 casos?");
  await expect(modal.getByRole("button", { name: "Indeferir" })).toBeDisabled();
  await modal.getByLabel("Justificativa").fill("Cadastro em duplicidade");
  await modal.getByRole("button", { name: "Indeferir" }).click();
  await expect(page.locator("[data-sonner-toast]")).toContainText(["2 casos indeferidos."]);
  expect(lotes).toEqual([{ ids: [21, 22], justif_indeferimento: "Cadastro em duplicidade" }]);
  await expect(page.getByText("casos selecionados")).toHaveCount(0);
});
async function listaCasos(page) {
  await setup(page);
  const consultas = [];
  await page.route(/\/api\/caso\/?\?/, (r) => {
    consultas.push(new URL(r.request().url()).searchParams);
    return r.fulfill({ json: { success: true, data: { items: [caso], total: 1, page: 1, per_page: 20, total_pages: 1 } } });
  });
  return consultas;
}
const abaCasos = (page, nome) => page.getByTestId("abas-casos").getByRole("link", { name: nome });
async function opcoesDeferimento(page) {
  await page.getByLabel("Deferimento").click();
  const opcoes = await page.getByRole("listbox").getByRole("option").allTextContents();
  await page.keyboard.press("Escape");
  return opcoes.map((o) => o.trim());
}

test("casos: abas por grupo vão para a URL, filtram o menu e o voltar funciona", async ({ page }) => {
  const consultas = await listaCasos(page);
  await page.goto("/casos");
  // Padrão: Todos, como antes das abas.
  await expect(abaCasos(page, "Todos")).toHaveAttribute("aria-current", "page");
  expect(await opcoesDeferimento(page)).toEqual([
    "Todas as situações", "Aguardando Deferimento", "Ativo", "Indeferido", "Arquivado", "Solucionado",
  ]);

  await page.getByLabel("Deferimento").click();
  await page.getByRole("option", { name: "Arquivado" }).click();
  await expect(page).toHaveURL(/situacao_deferimento=arquivado/);

  // Arquivado cabe em Encerrados: fica.
  await abaCasos(page, "Encerrados").click();
  await expect(page).toHaveURL(/grupo=encerrados/);
  await expect(page).toHaveURL(/situacao_deferimento=arquivado/);
  expect(consultas.at(-1).get("grupo")).toBe("encerrados");
  expect(await opcoesDeferimento(page)).toEqual(["Todas as situações", "Indeferido", "Arquivado", "Solucionado"]);

  // Não cabe em Em aberto: é limpa.
  await abaCasos(page, "Em aberto").click();
  await expect(page).toHaveURL(/grupo=em_aberto/);
  await expect(page).not.toHaveURL(/situacao_deferimento/);
  await expect(page.getByLabel("Deferimento")).toHaveText("Todas as situações");
  expect(consultas.at(-1).get("situacao_deferimento")).toBeNull();
  expect(await opcoesDeferimento(page)).toEqual(["Todas as situações", "Aguardando Deferimento", "Ativo"]);

  await page.goBack();
  await expect(page).toHaveURL(/grupo=encerrados/);
  await expect(abaCasos(page, "Encerrados")).toHaveAttribute("aria-current", "page");
  await expect(page.getByLabel("Deferimento")).toHaveText("Arquivado");
});

test("casos: link antigo em_andamento abre a aba Em aberto", async ({ page }) => {
  const consultas = await listaCasos(page);
  await page.goto("/casos?estagiario=3&situacao_deferimento=em_andamento");
  await expect(abaCasos(page, "Em aberto")).toHaveAttribute("aria-current", "page");
  await expect(page.getByLabel("Deferimento")).toHaveText("Todas as situações");
  expect(consultas.at(-1).get("situacao_deferimento")).toBe("em_andamento");
});

test("casos: abas cabem no celular sem rolagem lateral da página", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await listaCasos(page);
  await page.goto("/casos?grupo=encerrados");
  for (const nome of ["Em aberto", "Encerrados", "Todos"]) await expect(abaCasos(page, nome)).toBeInViewport();
  const largura = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(largura).toBeLessThanOrEqual(390);
});

test("casos: Mediação aparece com rótulo e selo e é aceita na edição", async ({ page }) => {
  const mediacao = { ...caso, area_direito: "mediacao", sub_area: null, situacao_deferimento: "ativo" };
  const { writes, errors } = await setup(page, { caso: mediacao });
  await page.route(/\/api\/caso\/?\?/, (r) =>
    r.fulfill({ json: { success: true, data: { items: [mediacao], total: 1, page: 1, per_page: 10, total_pages: 1 } } }),
  );
  await page.goto("/casos");
  await expect(page.locator("tbody tr").first()).toContainText("Mediação");
  await page.goto("/casos/21");
  await expect(page.getByText("Mediação", { exact: true })).toBeVisible();
  await page.goto("/casos/21/editar");
  await expect(page.getByRole("combobox", { name: "Área do Direito" })).toContainText("Mediação");
  await page.locator("[name=descricao]").fill("Acordo em mediação");
  await page.locator("button[type=submit]").first().click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body).toMatchObject({ area_direito: "mediacao", descricao: "<p>Acordo em mediação</p>" });
  expect(errors).toEqual([]);
});
test("casos: área fora da lista pede área em português, sem listar valores internos", async ({ page }) => {
  const { writes } = await setup(page, { caso: { ...caso, area_direito: "revisar" } });
  await page.goto("/casos/21/editar");
  await expect(page.locator("[name=descricao]").first()).toBeVisible();
  await page.locator("button[type=submit]").first().click();
  await expect(page.getByText("Escolha uma área do direito")).toBeVisible();
  await expect(page.getByText(/Invalid|ambiental/)).toHaveCount(0);
  expect(writes).toHaveLength(0);
});
test("usuários: erro ao desativar avisa e mantém ativo; própria conta fica travada", async ({ page }) => {
  await setupListaUsuarios(page, true);
  await page.goto("/usuarios?search=Outra&show_inactive=false&funcao=all");
  const linha = page.getByRole("row", { name: /Outra Pessoa/ });
  await linha.getByRole("switch").click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Desativar" }).click();
  await expect(page.locator("[data-sonner-toast]")).toContainText(["Falha controlada"]);
  await page.getByRole("button", { name: "Cancelar" }).click();
  await expect(linha.getByRole("switch")).toBeChecked();
  await expect(page.getByRole("row", { name: /Admin Teste/ }).getByRole("switch")).toBeDisabled();
});
test("casos: desativar com filtro já aplicado atualiza a lista", async ({ page }) => {
  await setup(page);
  let ativo = true;
  await page.route(/\/api\/caso\/21$/, (r) => {
    ativo = false;
    return r.fulfill({ json: { success: true, data: null } });
  });
  await page.route(/\/api\/caso\/?\?/, (r) =>
    r.fulfill({ json: { success: true, data: { items: ativo ? [caso] : [], total: 1, page: 1, per_page: 10, total_pages: 1 } } }),
  );
  await page.goto("/casos");
  // O primeiro filtro põe os parâmetros no endereço; a partir daí a URL não muda mais.
  await page.getByLabel("Descrição, parte envolvida ou estagiário").fill("x");
  await expect(page).toHaveURL(/\?/);
  const lixeira = page.locator("tbody tr button.text-destructive");
  await lixeira.click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Desativar" }).click();
  await expect(lixeira).toHaveCount(0);
});
test("usuário mantém rascunho e mostra erro da API", async ({ page }) => {
  const { writes } = await setup(page, { failSave: true });
  await page.goto("/usuarios/1/editar");
  await page.locator("[name=nome]").fill("Rascunho preservado");
  await page.locator("button[type=submit]").click();
  await expect.poll(() => writes.length).toBe(1);
  await expect(
    page.getByText("Falha controlada ao salvar", { exact: true }),
  ).toBeVisible();
  await expect(page.locator("[name=nome]")).toHaveValue("Rascunho preservado");
  await expect(page).toHaveURL(/\/editar$/);
});
test("API: JSON, multipart e exceções com ou sem captureStackTrace", async ({
  page,
}) => {
  await setup(page);
  await page.goto("/login");
  // Cliente real; apenas ambiente SvelteKit e seleção de unidade são substituídos.
  const { build } = require("../../web/node_modules/esbuild");
  const path = require("node:path");
  const bundle = await build({
    stdin: {
      contents:
        "export { apiFetch } from './src/lib/api-client.ts'; export { ApiException } from './src/lib/types/api-response.ts';",
      resolveDir: path.resolve(__dirname, "../../web"),
    },
    bundle: true,
    write: false,
    format: "iife",
    globalName: "ApiClientTest",
    plugins: [
      {
        name: "ambiente-sintetico",
        setup(build) {
          build.onResolve(
            {
              filter:
                /^\$app\/env(?:\/public)?$|^\.\/stores\/unidade$/,
            },
            (args) => ({ path: args.path, namespace: "teste" }),
          );
          build.onLoad({ filter: /.*/, namespace: "teste" }, (args) => ({
            contents:
              args.path === "$app/env"
                ? "export const dev = false;"
                : args.path === "$app/env/public"
                  ? "export const PUBLIC_API_URL = undefined;"
                  : "export const unidadeAtivaId = () => 1;",
          }));
        },
      },
    ],
  });
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  const result = await page.evaluate(async () => {
    const { apiFetch, ApiException } = window.ApiClientTest;
    const calls = [];
    const fetcher = async (url, options) => {
      calls.push({
        type: options.headers.get("Content-Type"),
        same: options.body instanceof FormData,
      });
      return new Response("{}");
    };
    await apiFetch(
      "teste",
      { method: "POST", body: '{"nome":"teste"}' },
      fetcher,
    );
    const fd = new FormData();
    fd.append("arquivo", new File(["teste"], "arquivo.txt"));
    await apiFetch("teste", { method: "POST", body: fd }, fetcher);
    await apiFetch(
      "teste",
      {
        method: "POST",
        body: "texto",
        headers: { "Content-Type": "text/plain" },
      },
      fetcher,
    );
    const normal = new ApiException("normal", "CODIGO", null, 400);
    const original = Object.getOwnPropertyDescriptor(
      Error,
      "captureStackTrace",
    );
    let fallback;
    try {
      delete Error.captureStackTrace;
      fallback = new ApiException("fallback").message;
    } finally {
      if (original) Object.defineProperty(Error, "captureStackTrace", original);
    }
    return {
      calls,
      name: normal.name,
      code: normal.code,
      status: normal.statusCode,
      stack: !!normal.stack,
      fallback,
    };
  });
  expect(result).toEqual({
    calls: [
      { type: "application/json", same: false },
      { type: null, same: true },
      { type: "text/plain", same: false },
    ],
    name: "ApiException",
    code: "CODIGO",
    status: 400,
    stack: true,
    fallback: "fallback",
  });
});

test("valor legado fora do enum não é salvo como opção arbitrária", async ({
  page,
}) => {
  const { writes } = await setup(page, {
    parceiro: { ...parceiro, regiao: "regiao-legada" },
  });
  await page.goto("/plantao/assistencias-judiciarias/31/editar");
  await expect(page.locator("[name=nome]")).toHaveValue("Parceiro Teste");
  await page.locator("button[type=submit]").click();
  await expect(
    page.getByText("Selecione a região", { exact: true }),
  ).toBeVisible();
  expect(writes).toHaveLength(0);
});

test("navegação SPA troca o registro do formulário sem reaproveitar dados antigos", async ({
  page,
}) => {
  const { writes } = await setup(page, {
    user2: {
      ...user,
      id: 2,
      nome: "Outra Pessoa",
      email: "outra@example.test",
    },
  });
  await page.goto("/usuarios/1/editar");
  await expect(page.locator("[name=nome]")).toHaveValue("Admin Teste");
  await page.evaluate(() => {
    window.ensaioSPA = true;
    const a = document.createElement("a");
    a.href = "/usuarios/2/editar";
    a.textContent = "Outro registro de teste";
    a.style.cssText =
      "position:fixed;top:0;left:0;z-index:99999;background:white";
    document.body.append(a);
  });
  await page.getByRole("link", { name: "Outro registro de teste" }).click();
  await expect(page.locator("[name=nome]")).toHaveValue("Outra Pessoa");
  expect(await page.evaluate(() => window.ensaioSPA)).toBe(true);
  await page.locator("[name=nome]").fill("Outra Pessoa Editada");
  await page.locator("button[type=submit]").click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].path).toBe("/api/user/2");
  expect(writes[0].body.email).toBe("outra@example.test");
});

for (const file of ["selector.cjs", "pessoa-juridica.cjs"])
  test(`regressão existente: ${file}`, async () => {
    const { execFile } = require("node:child_process");
    const { promisify } = require("node:util");
    const path = require("node:path");
    await promisify(execFile)(process.execPath, [path.join(__dirname, file)], {
      env: {
        ...process.env,
        PLAYWRIGHT_MODULE: path.resolve(
          __dirname,
          "../../web/node_modules/playwright",
        ),
        GL_BASE_URL: "http://127.0.0.1:5302",
      },
      timeout: 40000,
    });
  });

for (const legacyCpf of ["", null, "123.456.789-00"]) {
  test(`cadastro legado preserva CPF ${JSON.stringify(legacyCpf)} e valida correção`, async ({
    page,
  }) => {
    const { writes, db } = await setup(page, {
      atendido: {
        ...atendido,
        cpf: legacyCpf,
        procurou_outro_local: "",
        pj_constituida: "",
      },
    });
    await page.goto("/plantao/atendidos-assistidos/11/editar");
    await expect(page.getByRole("note")).toBeVisible();
    await page.locator("[name=celular]").fill("31988881234");
    await page.locator("button[type=submit]").first().click();
    await expect.poll(() => writes.length).toBe(1);
    expect(writes[0].body).not.toHaveProperty("cpf");
    expect(writes[0].body).not.toHaveProperty("procurou_outro_local");
    expect(db.atendido.cpf).toBe(legacyCpf);
    await page.goto("/plantao/atendidos-assistidos/11/editar");
    await page.locator("[name=cpf]").fill("11111111111");
    await page.locator("button[type=submit]").first().click();
    await expect(page.locator("[name=cpf]")).toHaveAttribute(
      "aria-invalid",
      "true",
    );
    expect(writes).toHaveLength(1);
  });
}
for (const message of [
  "A busca no DJEN não está habilitada.",
  "Você não tem permissão para executar esta ação.",
]) {
  test(`403 preserva mensagem: ${message}`, async ({ page }) => {
    await setup(page);
    await page.route("**/api/djen/**", (route) =>
      route.fulfill({
        status: 403,
        json: { success: false, error: { message, code: "FORBIDDEN" } },
      }),
    );
    await page.goto("/djen");
    await expect(page.getByText(message, { exact: true })).toBeVisible();
  });
}

async function acervoSetup(page, { criados = [], buscaFalha = [], rotinaEmExecucao = false, atrasoBusca = 0 } = {}) {
  // Resposta de POST djen/busca-parte/importar (ImportacaoBuscaParte em web/src/lib/types/djen.ts).
  let proximaParte = 900;
  const importacao = body => ({ novas: body.ids.length, atualizadas: 0, vinculadas: body.ids.length, processos_criados: criados.splice(0),
    nao_encontradas: [], id_parte: body.parte_nova ? proximaParte++ : null });
  const state = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const items = [1, 2].map(id => ({ id, id_djen: 98000 + id, numero_processo: '00000000020268130001', data_disponibilizacao: '2026-11-05', sigla_tribunal: 'TJMG', nome_orgao: 'Vara fictícia', resumo: 'Prazo de quinze dias.', rotulo: 'nao_classificado', origem: 'captura', situacao: 'nao_importada', comunicacao_id: null, id_processo: null, id_caso: null }));
  const actions = [];
  const mudancas = [];
  await page.route('**/api/djen/**', async route => {
    const req = route.request(), url = new URL(req.url());
    let data;
    if (req.method() === 'POST' && url.pathname.endsWith('/desfazer')) {
      // Como no servidor: a reversão restaura o estado anterior pela mudança indicada.
      const body = req.postDataJSON(); actions.push({ path: url.pathname, body });
      const mudanca = mudancas[body.historico_id - 1];
      mudanca.item.rotulo = mudanca.anterior;
      data = { rotulo: mudanca.anterior };
    } else if (req.method() === 'POST') {
      const body = req.postDataJSON(); actions.push({ path: url.pathname, body });
      const historico = {};
      for (const item of items.filter(i => body.ids?.includes(i.id_djen))) {
        if (url.pathname.endsWith('/classificar') && item.rotulo !== body.rotulo) historico[item.id_djen] = mudancas.push({ item, anterior: item.rotulo });
        if (url.pathname.endsWith('/classificar')) item.rotulo = body.rotulo;
        if (url.pathname.endsWith('/importar')) { item.rotulo = 'relevante'; item.situacao = 'vinculada'; item.comunicacao_id = item.id; item.id_processo = 71; }
        if (url.pathname.endsWith('/descartar')) { item.rotulo = 'irrelevante'; item.situacao = 'descartada'; }
      }
      // Importar responde com o contrato real (ImportacaoBuscaParte).
      data = url.pathname.endsWith('/importar')
        ? importacao(body)
        : { classificadas: body.ids.length, descartadas: body.ids.length, historico };
    } else if (/\/acervo\/\d+$/.test(url.pathname)) {
      const item = items.find(i => i.id === Number(url.pathname.split('/').pop()));
      data = { ...item, texto_plano: '<script>não executar</script> Texto integral fictício', link: 'https://tribunal.exemplo.invalid/documento/98001', link_certidao: 'https://comunicaapi.pje.jus.br/api/v1/comunicacao/hashficticio/certidao', historico: [] };
    } else if (url.pathname.endsWith('/acervo')) {
      const filtro = url.searchParams.get('rotulo');
      const lista = items.filter(i => !filtro || i.rotulo === filtro);
      data = { items: lista, total: lista.length, page: 1, per_page: 20 };
    } else if (url.pathname.endsWith('/resumo')) data = { total: 2, por_rotulo: {}, por_origem: {}, com_texto: 2 };
    else if (url.pathname.endsWith('/status')) data = { filtros: { tribunais: [], tipos: [] } };
    else data = { items: [], total: 0, page: 1, per_page: 20 };
    await route.fulfill({ json: { success: true, data } });
  });
  // Busca do histórico completo de cada processo criado na importação.
  const buscas = [];
  await page.route(/\/api\/processos\/\d+\/djen\/buscar$/, async route => {
    const id = Number(new URL(route.request().url()).pathname.split('/')[3]);
    buscas.push(id);
    if (atrasoBusca) await new Promise(r => setTimeout(r, atrasoBusca));
    if (rotinaEmExecucao) return route.fulfill({ status: 422, json: { success: false, error: { message: 'Há uma consulta DJEN em execução. Tente novamente em alguns minutos.', code: 'DJEN_EM_EXECUCAO' } } });
    if (buscaFalha.includes(id)) return route.fulfill({ status: 422, json: { success: false, error: { message: 'O DJEN não respondeu.', code: 'DJEN_INDISPONIVEL' } } });
    await route.fulfill({ json: { success: true, data: { novas: 3, atualizadas: 0, vinculadas: 3, djen_consultado_em: '2026-12-15T10:00:00' } } });
  });
  return { ...state, actions, items, importacao, buscas };
}

// Sem caixa global: cada publicação que aguarda parte recebe "Sem parte" na própria linha.
async function importarSemParte(page) {
 await page.getByRole('button',{name:'Importar',exact:true}).click();
 const dialog=page.getByRole('dialog');
 await expect(dialog).toContainText('publicações para importar');
 const pendentes=dialog.getByRole('combobox',{name:/^Parte da publicação/}).filter({hasText:'Escolha a parte'});
 while(await pendentes.count()){
  await pendentes.first().click();
  await page.getByRole('option',{name:'Sem parte',exact:true}).click();
 }
 await dialog.getByRole('button',{name:/^Confirmar importação/}).click();
 await expect(dialog).toContainText('Os lotes concluídos estão salvos.');
 await dialog.getByRole('button',{name:'Fechar',exact:true}).click();
}

test('DJEN: importar parte do acervo preserva o restante para depois', async ({ page }) => {
  const state = await acervoSetup(page);
  await page.goto('/djen');
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98001' }).check();
  await importarSemParte(page);
  await expect(page.getByRole('link', { name: 'Processo #71' })).toBeVisible();
  expect(state.items[0].rotulo).toBe('relevante');
  expect(state.items[1].rotulo).toBe('nao_classificado');
  await page.reload();
  await expect(page.getByRole('checkbox', { name: 'Selecionar publicação 98002' })).toBeVisible();
  expect(state.actions).toHaveLength(1);
  expect(state.buscas).toEqual([]);
  expect(state.errors).toEqual([]);
});

test('DJEN: importação busca o histórico só dos processos criados; falha fica para a rotina', async ({ page }) => {
  const state = await acervoSetup(page, { criados: [71, 72, 73], buscaFalha: [72] });
  await page.goto('/djen');
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98001' }).check();
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98002' }).check();
  await importarSemParte(page);
  const resumo = 'Histórico completo buscado em 1 de 3 processo(s) criado(s); 2 ficaram para a rotina das 04h.';
  await expect(page.getByText(resumo).first()).toBeVisible();
  // A região de status estável (fora do toast) também anuncia o resultado.
  await expect(page.getByRole('status').filter({ hasText: resumo }).first()).toBeAttached();
  // Um por vez, parando na primeira falha: o 73 nem é consultado.
  expect(state.buscas).toEqual([71, 72]);
  expect(state.errors).toEqual([]);
});

// Segura a 1ª busca de histórico até `soltar()`: dá tempo de sair da tela com ela em curso.
async function seguraHistorico(page) {
  let soltar;
  const solta = new Promise(r => (soltar = r));
  const enviadas = [];
  await page.route(/\/api\/processos\/\d+\/djen\/buscar$/, async route => {
    enviadas.push(Number(new URL(route.request().url()).pathname.split('/')[3]));
    await solta;
    await route.fallback().catch(() => {});
  });
  return { soltar: () => soltar(), enviadas };
}

// Durante a 1ª busca: o foco não se perde, sair pede confirmação (beforeunload) e a
// navegação interna não trava; o 72 nunca é enviado e fica pendente para a rotina.
async function saiDuranteOHistorico(page, state, { soltar, enviadas }) {
  await expect.poll(() => enviadas).toEqual([71]);
  await expect(page.getByRole('status').filter({ hasText: 'Buscando o histórico completo do processo criado 1 de 2.' }).first()).toBeAttached();
  expect(await page.evaluate(() => document.activeElement !== document.body)).toBe(true);
  expect(await page.evaluate(() => {
    const e = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(e);
    return e.defaultPrevented;
  })).toBe(true);
  await page.keyboard.press('Escape');
  await page.getByRole('link', { name: 'Sobre', exact: true }).click();
  await expect(page).toHaveURL(/\/sobre/);
  soltar();
  await page.waitForTimeout(500);
  expect(enviadas).toEqual([71]);
  await expect(page.getByText(/Histórico completo buscado/)).toHaveCount(0);
  expect(state.errors).toEqual([]);
}

test('DJEN: sair do acervo durante o histórico interrompe a fila (lote)', async ({ page }) => {
  const state = await acervoSetup(page, { criados: [71, 72] });
  const segura = await seguraHistorico(page);
  await page.goto('/djen');
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98001' }).check();
  await page.getByRole('button',{name:'Importar',exact:true}).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox',{name:/^Parte da publicação/}).click();
  await page.getByRole('option',{name:'Sem parte',exact:true}).click();
  await dialog.getByRole('button',{name:/^Confirmar importação/}).click();
  // O confirmar fica desabilitado: o foco vai para "Fechar", e o diálogo já pode ser fechado.
  await expect(dialog.getByRole('button',{name:'Fechar',exact:true})).toBeFocused();
  await expect(dialog.getByRole('status').filter({ hasText: 'processo criado 1 de 2' })).toBeVisible();
  await saiDuranteOHistorico(page, state, segura);
});

test('DJEN: rotina em execução avisa e conta os processos que ficaram para ela', async ({ page }) => {
  const state = await acervoSetup(page, { criados: [71, 72], rotinaEmExecucao: true });
  await page.goto('/djen');
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98001' }).check();
  await page.getByRole('button',{name:'Importar',exact:true}).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('combobox',{name:/^Parte da publicação/}).click();
  await page.getByRole('option',{name:'Sem parte',exact:true}).click();
  await dialog.getByRole('button',{name:/^Confirmar importação/}).click();
  const aviso = 'A rotina do DJEN está em execução agora: 2 processo(s) criado(s) ficaram para ela. Histórico completo buscado em 0 de 2 processo(s) criado(s).';
  // Com o diálogo aberto, o aviso chega à região de status dele (a de fora fica calada).
  await expect(dialog.getByRole('status').filter({ hasText: aviso })).toBeAttached();
  // Parou no 1º: o 72 não é enviado com a trava ocupada.
  expect(state.buscas).toEqual([71]);
  expect(state.errors).toEqual([]);
});

// O leitor de tela descartava a 1ª etapa da importação unitária: a região é sempre o
// mesmo nó, muda só o texto, cada etapa e o resultado chegam nela e nenhuma outra
// região do histórico fala junto.
test('DJEN: região de status do histórico anuncia cada etapa no mesmo nó (uma publicação)', async ({ page }) => {
  const state = await acervoSetup(page, { criados: [71, 72], atrasoBusca: 1500 });
  state.items[0].atendidos_sugeridos = [{ id: 42, nome: 'Parte Fictícia' }];
  await page.goto('/djen');
  await expect(page.getByRole('button', { name: 'Importar publicação', exact: true }).first()).toBeVisible();
  expect(await page.locator('[data-historico-djen]').count()).toBeGreaterThan(0);
  await page.evaluate(() => {
    const regioes = [...document.querySelectorAll('[data-historico-djen]')];
    window.__regioes = regioes;
    window.__falas = [];
    for (const [i, r] of regioes.entries())
      new MutationObserver(() => { const t = r.textContent.trim(); if (t) window.__falas.push([i, t]); })
        .observe(r, { childList: true, characterData: true, subtree: true });
  });
  await page.getByRole('button', { name: 'Importar publicação', exact: true }).first().click();
  await page.getByRole('dialog').getByRole('button', { name: 'Confirmar parte e importar', exact: true }).click();
  const resumo = 'Histórico completo buscado em 2 de 2 processo(s) criado(s).';
  await expect(page.getByText(resumo).first()).toBeVisible();
  // O resumo entra na região no ritmo da fala, depois do toast.
  await expect.poll(() => page.evaluate(() => window.__falas.at(-1)?.[1])).toBe(resumo);
  const { falas, mesmos } = await page.evaluate(() => ({
    falas: window.__falas,
    mesmos: window.__regioes.every((r, i) => r === document.querySelectorAll('[data-historico-djen]')[i] && r.isConnected)
  }));
  expect(mesmos).toBe(true);
  const quem = new Set(falas.map(([i]) => i));
  expect(quem.size).toBe(1);
  expect(falas.map(([, t]) => t)).toEqual([
    'Buscando o histórico completo do processo criado 1 de 2.',
    'Buscando o histórico completo do processo criado 2 de 2.',
    resumo,
  ]);
  expect(state.errors).toEqual([]);
});

// Respostas mais rápidas que a fala: as etapas podem nem ser escritas, mas o resumo
// chega à região por último, depois da última etapa e com intervalo para ser lido.
test('DJEN: com respostas rápidas o resumo do histórico chega por último à região', async ({ page }) => {
  const state = await acervoSetup(page, { criados: [71, 72, 73] });
  state.items[0].atendidos_sugeridos = [{ id: 42, nome: 'Parte Fictícia' }];
  await page.goto('/djen');
  await expect(page.getByRole('button', { name: 'Importar publicação', exact: true }).first()).toBeVisible();
  await page.evaluate(() => {
    window.__falas = [];
    for (const r of document.querySelectorAll('[data-historico-djen]'))
      new MutationObserver(() => { const t = r.textContent.trim(); if (t) window.__falas.push([t, performance.now()]); })
        .observe(r, { childList: true, characterData: true, subtree: true });
  });
  await page.getByRole('button', { name: 'Importar publicação', exact: true }).first().click();
  await page.getByRole('dialog').getByRole('button', { name: 'Confirmar parte e importar', exact: true }).click();
  const resumo = 'Histórico completo buscado em 3 de 3 processo(s) criado(s).';
  await expect(page.getByText(resumo).first()).toBeVisible();
  await expect.poll(() => page.evaluate(() => window.__falas.at(-1)?.[0])).toBe(resumo);
  await page.waitForTimeout(1600);
  const falas = await page.evaluate(() => window.__falas);
  expect(state.buscas).toEqual([71, 72, 73]);
  expect(falas.at(-1)[0]).toBe(resumo);
  expect(falas.filter(([t]) => t === resumo)).toHaveLength(1);
  for (let i = 1; i < falas.length; i++) expect(falas[i][1] - falas[i - 1][1]).toBeGreaterThanOrEqual(1400);
  expect(state.errors).toEqual([]);
});

test('DJEN: sair do acervo durante o histórico interrompe a fila (uma publicação)', async ({ page }) => {
  const state = await acervoSetup(page, { criados: [71, 72] });
  state.items[0].atendidos_sugeridos = [{ id: 42, nome: 'Parte Fictícia' }];
  const segura = await seguraHistorico(page);
  await page.goto('/djen');
  await page.getByRole('button', { name: 'Importar publicação', exact: true }).first().click();
  await page.getByRole('dialog').getByRole('button', { name: 'Confirmar parte e importar', exact: true }).click();
  await saiDuranteOHistorico(page, state, segura);
});

test('DJEN: sair da busca por parte durante o histórico interrompe a fila', async ({ page }) => {
  const state = await acervoSetup(page, { criados: [71, 72] });
  await page.route('**/api/djen/busca-parte?**', route => route.fulfill({ json: { success: true, data: {
    items: [{ id_djen: 98001, data_disponibilizacao: '2026-11-05', numero_processo: '00000000020268130001', numero_processo_mascara: null,
      sigla_tribunal: 'TJMG', nome_orgao: null, tipo_comunicacao: null, tipo_documento: null, nome_classe: null, destinatarios: [],
      resumo: null, link: null, ativo: true, ja_no_banco: false, publicacao_id: null, processo_id: 5, processo_id_caso: null, rotulo: null }],
    total: 1, truncado: false, nomes: ['Parte Fictícia'], de: '2026-11-01', ate: '2026-11-10', tribunais: [] } } }));
  const segura = await seguraHistorico(page);
  await page.goto('/djen/busca-parte');
  await page.getByLabel('Nome da parte', { exact: true }).fill('Parte Fictícia');
  await page.getByRole('button', { name: 'Buscar no DJEN', exact: true }).click();
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98001' }).check();
  await page.getByRole('button', { name: 'Importar selecionadas (1)', exact: true }).click();
  await saiDuranteOHistorico(page, state, segura);
});

test('DJEN: descarte operacional marca irrelevante', async ({ page }) => {
  const state = await acervoSetup(page);
  await page.goto('/djen');
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98002' }).check();
  await page.getByRole('button', { name: 'Descartar', exact: true }).click();
  await expect(page.getByRole('table',{name:'Publicações'}).getByText('Descartado',{exact:true})).toBeVisible();
  expect(state.items[1].rotulo).toBe('irrelevante');
  expect(state.errors).toEqual([]);
});

test('DJEN: atalho no acesso rápido abre Publicações e só aparece com o DJEN ligado', async ({ page }) => {
  const { errors } = await setup(page);
  await page.goto('/');
  const main = page.getByRole('main');
  await expect(main.getByRole('link', { name: 'Casos', exact: true })).toBeVisible();
  await expect(main.getByRole('link', { name: 'DJEN', exact: true })).toHaveCount(0);

  await page.unrouteAll({ behavior: 'ignoreErrors' });
  const ligado = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  await page.goto('/');
  await expect(main.getByRole('link', { name: 'DJEN', exact: true })).toHaveAttribute('href', '/djen');
  expect(errors).toEqual([]);
  expect(ligado.errors).toEqual([]);
});

test('DJEN: filtro Não analisado não derruba a página de publicações', async ({ page }) => {
  const state = await acervoSetup(page);
  // Como na API real: djen/publicacoes só conhece vinculada, pendente e descartada.
  const publicacoes = [];
  await page.route('**/api/djen/publicacoes?**', route => {
    const situacao = new URL(route.request().url()).searchParams.get('situacao');
    publicacoes.push(situacao);
    if (situacao && !['vinculada', 'pendente', 'descartada'].includes(situacao))
      return route.fulfill({ status: 400, json: { success: false, message: 'Situação inválida' } });
    return route.fulfill({ json: { success: true, data: { items: [], total: 0, page: 1, per_page: 20 } } });
  });
  await page.goto('/djen');
  await page.getByRole('combobox', { name: 'Situação', exact: true }).click();
  await page.getByRole('option', { name: 'Não analisado', exact: true }).click();
  await expect.poll(() => new URL(page.url()).searchParams.get('situacao')).toBe('nao_importada');
  await expect(page.getByRole('checkbox', { name: 'Selecionar publicação 98001' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('checkbox', { name: 'Selecionar publicação 98001' })).toBeVisible();
  await expect(page.getByText('Situação inválida')).toHaveCount(0);
  expect(publicacoes).toEqual([]);
  expect(state.errors).toEqual([]);
});

test('DJEN: etiqueta de origem longa quebra linha e não invade a coluna vizinha', async ({ page }) => {
  const state = await acervoSetup(page);
  const nome = 'MAGNÍFICO REITOR DA UNIVERSIDADE FEDERAL DE MINAS GERAIS';
  state.items[0].origens = [{ tipo: 'nome', valor: nome, automatica: true }, { tipo: 'processo', valor: '00000000020268130001', automatica: true }];
  state.items[0].partes = [`${nome} - UNIVERSIDADE FEDERAL DE MINAS GERAIS`];
  // Linhas de texto renderizadas, pela altura do nó de texto (não só a caixa da etiqueta).
  // Linhas ocupadas por um trecho de texto dentro do elemento (todo o texto, se sem trecho).
  const linhas = (el, trecho) => {
    const r = document.createRange(), w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    if (!trecho) r.selectNodeContents(el);
    for (let n; trecho && (n = w.nextNode());) {
      const i = n.data.indexOf(trecho);
      if (i >= 0) { r.setStart(n, i); r.setEnd(n, i + trecho.length); break; }
    }
    return new Set([...r.getClientRects()].map(c => Math.round(c.top))).size;
  };
  const numero = '0000000-00.2026.8.13.0001';
  for (const width of [1280, 1024, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/djen');
    const origens = page.getByLabel('Origem da publicação').first();
    const etiqueta = origens.getByText(`Nome: ${nome}`);
    const processo = origens.locator('[data-slot=badge]', { hasText: `Processo ${numero}` });
    await expect(etiqueta).toBeVisible();
    await expect(processo).toBeVisible();
    for (const el of [etiqueta, processo]) {
      // A etiqueta cabe na própria célula, nas duas bordas, sem recortar texto por dentro.
      const m = await el.evaluate(e => { const c = e.getBoundingClientRect(), td = e.closest('td').getBoundingClientRect(); return { left: c.left, right: c.right, tdLeft: td.left, tdRight: td.right, scroll: e.scrollWidth, client: e.clientWidth }; });
      expect(m.left, `largura ${width}`).toBeGreaterThanOrEqual(m.tdLeft);
      expect(m.right, `largura ${width}`).toBeLessThanOrEqual(m.tdRight);
      expect(m.scroll, `largura ${width}`).toBeLessThanOrEqual(m.client);
    }
    // O nome longo quebra em mais de uma linha; o CNJ da etiqueta fica inteiro em uma.
    expect(await etiqueta.evaluate(linhas), `largura ${width}`).toBeGreaterThan(1);
    expect(await processo.evaluate(linhas, numero), `largura ${width}`).toBe(1);
  }
  expect(state.errors).toEqual([]);
});

test('DJEN: busca e monitoramento busca, monitora, pausa e navega pelas abas', async ({ page }) => {
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  let items = [];
  const actions = [], buscas = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const body = req.method() === 'GET' ? null : req.postDataJSON();
    let data;
    if (path.endsWith('/logs')) data = {items: [],total:0,page:1,per_page:30,retencao_dias:90};
    else if (path.endsWith('/buscar')) { buscas.push(body); data = [{status:'ok',encontradas:1,novas:0,vinculadas:0}]; }
    else if (req.method() === 'POST') {
      actions.push(body);
      items = [{id:1,tipo:body.tipo,valor:body.valor,tribunais:[],ativo:true,automatico:false,unidade_id:1,ultimo_sucesso:null}]; data=paginaMonitor(items,req.url());
    } else if(req.method()==='PATCH') {items[0].ativo=body.ativo;data={};}
    else data=paginaMonitor(items,req.url());
    await route.fulfill({json:{success:true,data}});
  });
  await page.goto('/djen/monitoramento');
  await expect(page.getByRole('heading',{name:'Busca e monitoramento'})).toBeVisible();
  await expect(page).toHaveTitle(/Busca e monitoramento/);
  const secoes = page.getByRole('navigation', { name: 'Seções do DJEN' });
  await expect(secoes.getByRole('link', { name: 'Buscar agora' })).toHaveAttribute('aria-current', 'page');
  await page.getByRole('navigation', { name: 'Buscar por' }).getByRole('link', { name: 'OAB', exact: true }).click();
  await expect(page).toHaveURL(/tipo=oab$/);
  await page.getByPlaceholder('123456/MG').fill('123456/MG');
  await page.getByLabel('De', { exact: true }).fill('2026-12-01');
  await page.getByLabel('Até', { exact: true }).fill('2026-12-14');
  await page.getByRole('button',{name:'Buscar agora',exact:true}).click();
  await expect(page.getByText('1 publicação encontrada, 0 novas no acervo, 1 já estava lá, nenhum vínculo novo com processo nesta busca.')).toBeVisible();
  expect(buscas).toEqual([{ tipo: 'oab', valor: '123456/MG', tribunais: [], unidade_id: 1, de: '2026-12-01', ate: '2026-12-14' }]);
  await expect(page.getByRole('link',{name:'Ver no acervo',exact:true})).toHaveAttribute('href', '/djen?oab=123456%2FMG&inicio=2026-12-01&fim=2026-12-14');
  await page.getByRole('button',{name:'Adicionar ao monitoramento',exact:true}).click();
  await expect.poll(() => actions.length).toBe(1);
  expect(actions[0]).toEqual({ tipo: 'oab', valor: '123456/MG', tribunais: [], unidade_id: 1 });
  // Depois de incluir, o resultado leva à lista de monitorados do mesmo tipo.
  await page.getByRole('link',{name:'Adicionado ao monitoramento · ver em Monitorados',exact:true}).click();
  await expect(page).toHaveURL(/\?tipo=oab&aba=monitorados$/);
  await expect(page.getByText('123456/MG',{exact:true})).toBeVisible();
  // Busca manual não conta como varredura automática: o texto diz o que falta e quando volta.
  await expect(page.getByText(/^Ainda sem varredura automática · Próxima prevista: (hoje|amanhã) às \d\dh$/)).toBeVisible();
  await page.setViewportSize({width: 768, height: 1024});
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: '/tmp/djen-monitoramento.png', fullPage: true });
  await page.getByRole('button',{name:'Pausar',exact:true}).click();
  await expect(page.getByRole('button',{name:'Retomar',exact:true})).toBeVisible();
  await expect(page.getByText('Pausado: fica fora da varredura automática')).toBeVisible();
  await page.locator('section').getByRole('link',{name:'Buscar agora',exact:true}).click();
  await expect(page).toHaveURL(/\?tipo=oab&valor=123456%2FMG$/);
  await expect(page.getByPlaceholder('123456/MG')).toHaveValue('123456/MG');
  await secoes.getByRole('link', { name: 'Logs de varredura' }).click();
  await expect(page.getByText('Nenhuma consulta encontrada.')).toBeVisible();
  // Endereço antigo (?aba=parte) abre a lista daquele tipo.
  await page.goto('/djen/monitoramento?aba=parte');
  await expect(page.getByRole('navigation', { name: 'Tipos monitorados' }).getByRole('link', { name: /^Nome da parte/ }))
    .toHaveAttribute('aria-current', 'page');
});

test("processo sem caso: seleciona caso e atualiza detalhes após vincular", async ({ page }) => {
  const { errors } = await setup(page);
  const processo = {
    id: 91, especie: "Ação", numero: "0000001-00.2026.8.13.0000",
    id_caso: null, unidade_id: 1, status: true, id_criado_por: 1,
    partes: [], etiquetas: [], total_publicacoes: 2
  };
  let enviado;
  await page.route("**/api/processos/91", (route) =>
    route.fulfill({ json: { success: true, data: processo } }));
  await page.route("**/api/caso/?*", (route) =>
    route.fulfill({ json: { success: true, data: { ...empty, items: [caso], total: 1 } } }));
  await page.route("**/api/processos/91/vincular-caso", async (route) => {
    enviado = route.request().postDataJSON();
    processo.id_caso = 21;
    await route.fulfill({ json: { success: true, data: { processo, eventos_criados: 2 } } });
  });
  await page.goto("/processos/91");
  await page.getByRole("button", { name: "Vincular a caso", exact: true }).click();
  await expect(page.getByRole("button", { name: "Confirmar vínculo" })).toBeDisabled();
  await page.getByLabel("Número do caso ou texto da busca").fill("21");
  await page.getByRole("button", { name: "Buscar", exact: true }).click();
  await page.getByRole("radio").check();
  await page.getByRole("button", { name: "Confirmar vínculo" }).click();
  await expect(page.getByRole("link", { name: "Caso #21", exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Vincular a caso", exact: true })).toHaveCount(0);
  expect(enviado).toEqual({ caso_id: 21 });
  expect(errors).toEqual([]);
});

// --- partes do processo (PR #467) ------------------------------------------
const parteSemAtendido = {
  id: 5, tipo: "juridica", id_atendido: null, nome: "Banco Fictício", cpf: null,
  cnpj: "11222333000181", obs: null, ativo: true, sem_triagem: false, pode_editar: true,
  ficha_visivel: false, nomes: [],
};
const parteLigada = {
  ...parteSemAtendido, id: 6, tipo: "fisica", id_atendido: 11, nome: "Pessoa Teste",
  cpf: "52998224725", cnpj: null,
};
const vinculo = (p, lado) => ({
  id: p.id, id_parte: p.id, nome: p.nome, tipo: p.tipo, id_atendido: p.id_atendido,
  polo: null, lado, sem_triagem: false, pode_editar: p.pode_editar,
  ficha_visivel: false, origem: "processo",
});
async function processoComPartes(page, overrides = {}) {
  const ctx = await setup(page, overrides);
  const chamadas = [];
  const nomes = { 5: [], 6: [] };
  const processo = {
    id: 91, especie: "Ação", numero: "0000001-00.2026.8.13.0000", id_caso: null,
    unidade_id: 1, status: true, id_criado_por: 1, total_publicacoes: 0, etiquetas: [],
    partes: [vinculo(parteSemAtendido, "adversario"), vinculo(parteLigada, "representado")],
  };
  await page.route("**/api/processos/91", (r) => r.fulfill({ json: { success: true, data: processo } }));
  await page.route(/\/api\/partes\/\d+(\/.*)?$/, async (route) => {
    const req = route.request();
    const [, id, resto] = new URL(req.url()).pathname.match(/\/api\/partes\/(\d+)(\/.*)?$/);
    chamadas.push({ metodo: req.method(), caminho: resto ?? "", corpo: req.postDataJSON?.() ?? null });
    const parte = { 5: parteSemAtendido, 6: parteLigada }[id];
    let data = parte;
    if (resto === "/nomes" && req.method() === "POST") {
      nomes[id] = [...nomes[id], { id: 70 + nomes[id].length, nome: req.postDataJSON().nome }];
      return route.fulfill({ status: 201, json: { success: true, data: nomes[id] } });
    }
    if (resto === "/nomes") data = nomes[id];
    if (resto === "/auditoria")
      data = [{
        id: 1, criado_em: "2026-12-07T12:00:00Z", id_usuario: 1, autor: "Admin Teste",
        unidade_id: 1, entidade: "parte", id_entidade: Number(id), origem: "tela_partes",
        acao: "criar", antes: null, depois: { nome: parte.nome, cnpj: parte.cnpj },
      }];
    if (resto === "/desvincular") data = { ...parte, id_atendido: null };
    await route.fulfill({ json: { success: true, data } });
  });
  await page.goto("/processos/91");
  return { ...ctx, chamadas };
}

test("partes: cadastro por documento de atendido não grava parte e leva o documento ao processo", async ({ page }) => {
  const { errors } = await setup(page);
  let processoEnviado;
  await page.route("**/api/partes/conferir", (route) =>
    route.fulfill({ json: { success: true, data: {
      candidata: { id_parte: null, id_atendido: 11, nome: "Pessoa Teste", tipo: "fisica", sem_triagem: false },
      aviso: { codigo: "documento_de_atendido", id_atendido: 11, nome: "Pessoa Teste",
        unidade: "Belo Horizonte", mensagem: "O documento é de Pessoa Teste: a parte é esse cadastro." },
    } } }));
  await page.route("**/api/processos", async (route) => {
    processoEnviado = route.request().postDataJSON();
    await route.fulfill({ status: 201, json: { success: true, data: { id: 92 } } });
  });
  await page.goto("/processos/novo");
  await page.getByRole("combobox").filter({ hasText: "Espécie" }).click();
  await page.getByRole("option").first().click();
  await page.getByRole("button", { name: "Cadastrar parte" }).click();
  await page.locator("#parte-nome").fill("Nome digitado");
  await page.locator("#parte-cpf").fill("529.982.247-25");
  await page.getByRole("button", { name: "Incluir", exact: true }).click();
  await expect(page.getByLabel("Lado de Pessoa Teste")).toHaveText(/Adversário/);
  await page.getByRole("button", { name: "Criar Processo" }).click();
  await expect.poll(() => processoEnviado).toBeTruthy();
  expect(processoEnviado.partes).toEqual([
    { id_atendido: 11, documento: "52998224725", polo: null, lado: "adversario" },
  ]);
  expect(errors).toEqual([]);
});

// Parte sem atendido: o diálogo só consulta; a parte nasce com o processo.
async function rotasParteNova(page, urlProcesso, { falhar = false } = {}) {
  const chamadas = { conferir: [], gravacoes: [], processo: [] };
  await page.route("**/api/partes/conferir", async (route) => {
    chamadas.conferir.push(route.request().postDataJSON());
    await route.fulfill({ json: { success: true, data: { candidata: null, aviso: null } } });
  });
  // Qualquer outra escrita em /api/partes seria a parte gravada antes da hora.
  await page.route(/\/api\/partes(\/\d+.*)?$/, async (route) => {
    if (route.request().method() !== "GET") chamadas.gravacoes.push(route.request().url());
    await route.fulfill({ json: { success: true, data: [] } });
  });
  // Detalhe aberto depois de criar.
  await page.route("**/api/processos/92", (route) => route.fulfill({ json: { success: true, data: {
    id: 92, especie: "Ação", numero: null, id_caso: null, unidade_id: 1, status: true, id_criado_por: 1,
    partes: [], atendidos_do_caso_fora: [], etiquetas: [], total_publicacoes: 0,
  } } }));
  await page.route(urlProcesso, async (route) => {
    if (route.request().method() === "GET") return route.fallback();
    chamadas.processo.push(route.request().postDataJSON());
    if (falhar)
      return route.fulfill({ status: 409, json: { success: false, error: {
        code: "CONFLICT", details: { field: "cpf" },
        message: "O CPF de Empresa Nova Fictícia foi cadastrado por outra pessoa enquanto o processo era preenchido.",
      } } });
    await route.fulfill({ status: 201, json: { success: true, data: { id: 92, especie: "Ação", id_caso: 21 } } });
  });
  return chamadas;
}

async function incluirParteNova(page, escopo = page) {
  await escopo.getByRole("button", { name: "Cadastrar parte" }).click();
  await page.locator("#parte-nome").fill("Empresa Nova Fictícia");
  await page.locator("#parte-cnpj").fill("11.222.333/0001-81");
  await page.getByRole("button", { name: "Incluir", exact: true }).click();
  await expect(page.locator("#parte-nome")).toHaveCount(0);
  await expect(escopo.getByLabel("Lado de Empresa Nova Fictícia")).toHaveText(/Adversário/);
}

const parteNovaEnviada = {
  nova: { tipo: "fisica", nome: "Empresa Nova Fictícia", cpf: null, cnpj: "11222333000181", obs: null },
  polo: null,
  lado: "adversario",
};

test("partes: parte nova sem caso só é enviada ao salvar o processo; cancelar não grava", async ({ page }) => {
  const { errors } = await setup(page);
  const chamadas = await rotasParteNova(page, "**/api/processos");
  // Cancelar leva à lista de processos.
  await page.route("**/api/etiquetas", (r) => r.fulfill({ json: { success: true, data: [] } }));
  await page.route("**/api/processos?*", (r) => r.fulfill({ json: { success: true, data: empty } }));
  await page.goto("/processos/novo");
  await incluirParteNova(page);
  await expect(page.getByText("Nova", { exact: true })).toBeVisible();
  expect(chamadas.conferir).toHaveLength(1);
  expect(chamadas.conferir[0]).toMatchObject({ nome: "Empresa Nova Fictícia", cnpj: "11222333000181" });
  // Cancelar o formulário: nada gravado.
  await page.getByRole("button", { name: "Cancelar" }).click();
  await expect(page).not.toHaveURL(/\/processos\/novo$/);
  expect(chamadas.gravacoes).toEqual([]);
  expect(chamadas.processo).toEqual([]);

  // Salvar: a parte nova vai no corpo do processo.
  await page.goto("/processos/novo");
  await page.getByRole("combobox").filter({ hasText: "Espécie" }).click();
  await page.getByRole("option").first().click();
  await incluirParteNova(page);
  await page.getByRole("button", { name: "Criar Processo" }).click();
  await expect.poll(() => chamadas.processo.length).toBe(1);
  expect(chamadas.processo[0].partes).toEqual([parteNovaEnviada]);
  expect(chamadas.gravacoes).toEqual([]);
  expect(errors).toEqual([]);
});

test("partes: falha ao salvar o processo mantém a parte nova pendente e mostra o erro", async ({ page }) => {
  const { errors } = await setup(page);
  const chamadas = await rotasParteNova(page, "**/api/processos", { falhar: true });
  await page.goto("/processos/novo");
  await page.getByRole("combobox").filter({ hasText: "Espécie" }).click();
  await page.getByRole("option").first().click();
  await incluirParteNova(page);
  await page.getByRole("button", { name: "Criar Processo" }).click();
  await expect(page.locator("[data-sonner-toast]", { hasText: "foi cadastrado por outra pessoa" })).toBeVisible();
  await expect(page).toHaveURL(/\/processos\/novo$/);
  await expect(page.getByLabel("Lado de Empresa Nova Fictícia")).toBeVisible();
  expect(chamadas.processo).toHaveLength(1);
  expect(chamadas.gravacoes).toEqual([]);
  expect(errors).toEqual([]);
});

test("partes: diálogo do caso inclui parte nova só ao salvar; fechar não grava", async ({ page }) => {
  const { errors } = await setup(page, {
    caso: { ...caso, clientes: [atendido], pode_editar_processos: true },
  });
  const chamadas = await rotasParteNova(page, "**/api/caso/21/processos");
  await page.goto("/casos/21?aba=processos");
  const abrir = async () => {
    await page.getByRole("button", { name: /Novo Processo/i }).first().click();
    return page.getByRole("dialog");
  };
  let dialogo = await abrir();
  await incluirParteNova(page, dialogo);
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  expect(chamadas.gravacoes).toEqual([]);
  expect(chamadas.processo).toEqual([]);

  dialogo = await abrir();
  await dialogo.getByRole("combobox").filter({ hasText: "Espécie" }).click();
  await page.getByRole("option").first().click();
  await incluirParteNova(page, dialogo);
  await dialogo.getByRole("button", { name: /Criar Processo/i }).click();
  await expect.poll(() => chamadas.processo.length).toBe(1);
  expect(chamadas.processo[0].partes).toEqual([
    { id_atendido: 11, polo: null, lado: "representado" },
    parteNovaEnviada,
  ]);
  expect(chamadas.gravacoes).toEqual([]);
  expect(errors).toEqual([]);
});

test("partes: lápis do processo abre a página de edição da parte", async ({ page }) => {
  await processoComPartes(page);
  await expect(page.getByLabel("Editar dados de Banco Fictício")).toHaveAttribute(
    "href", "/processos/partes/5/editar");
  await page.getByLabel("Editar dados de Banco Fictício").click();
  await expect(page).toHaveURL(/\/processos\/partes\/5\/editar$/);
  await expect(page.getByRole("heading", { name: "Editar parte" })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("partes: variações da parte na ficha, sem espaços sobrando", async ({ page }) => {
  const { chamadas, errors } = await telaPartes(page);
  await page.goto("/processos/partes/5");
  await expect(page.getByText("BF Sigla", { exact: true })).toBeVisible();
  await page.getByLabel("Nova variação do nome").fill("  Banco   Fictício SA ");
  await page.getByRole("button", { name: "Adicionar", exact: true }).click();
  await expect(page.getByText("Banco Fictício SA", { exact: true })).toBeVisible();
  expect(chamadas).toContainEqual({ metodo: "POST", caminho: "/nomes", corpo: { nome: "Banco Fictício SA" } });
  expect(errors).toEqual([]);
});

test("partes: admin vê histórico com documento inteiro e desvincula com confirmação", async ({ page }) => {
  const { chamadas, errors } = await telaPartes(page);
  await page.goto("/processos/partes/5");
  const historico = page.getByRole("region", { name: "Histórico da parte" });
  await expect(historico.getByText("Criou")).toBeVisible();
  await expect(historico.getByText(/Admin Teste · Tela de partes/)).toBeVisible();
  await expect(historico.getByText("11222333000181")).toBeVisible();
  await page.goto("/processos/partes/5/editar");
  await expect(page.getByLabel("Nome", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Desvincular do atendido" })).toHaveCount(0);

  await page.goto("/processos/partes/6/editar");
  await page.getByRole("button", { name: "Desvincular do atendido" }).click();
  const confirmacao = page.getByRole("alertdialog");
  await expect(confirmacao).toContainText("Desvincular Pessoa Teste do atendido?");
  await confirmacao.getByRole("button", { name: "Cancelar" }).click();
  expect(chamadas.filter((c) => c.caminho === "/desvincular")).toEqual([]);
  await page.getByRole("button", { name: "Desvincular do atendido" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Desvincular", exact: true }).click();
  await expect.poll(() => chamadas.filter((c) => c.caminho === "/desvincular").length).toBe(1);
  expect(errors).toEqual([]);
});

test("partes: quem não é admin não vê histórico nem desvincular", async ({ page }) => {
  const { chamadas } = await telaPartes(page, { user: { ...user, urole: "orient" } });
  await page.goto("/processos/partes/6");
  await expect(page.getByLabel("Nova variação do nome")).toBeVisible();
  await expect(page.getByText("Histórico", { exact: true })).toHaveCount(0);
  await page.goto("/processos/partes/6/editar");
  await expect(page.getByLabel("Nome", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Desvincular do atendido" })).toHaveCount(0);
  expect(chamadas.filter((c) => c.caminho === "/auditoria")).toEqual([]);
});

// --- tela Partes (docs/plano-tela-partes.md) -------------------------------
const itemLista = (p, extra = {}) => ({
  id: p.id, nome: p.nome, tipo: p.tipo, id_atendido: p.id_atendido, sem_triagem: false, ativo: true,
  documento_mascarado: p.cpf ? "***.982.247-**" : "**.222.333/0001-**",
  total_processos: 1, total_processos_outras: 0, lados: ["adversario"], ...extra,
});
async function telaPartes(page, overrides = {}) {
  const ctx = await setup(page, overrides);
  const consultas = [];
  const chamadas = [];
  let nome = parteSemAtendido.nome;
  let variacoes = [{ id: 1, nome: "BF Sigla" }];
  await page.route(/\/api\/partes\/lista(\?.*)?$/, async (route) => {
    const q = new URL(route.request().url()).searchParams;
    consultas.push(Object.fromEntries(q));
    let items = [
      itemLista(parteSemAtendido, { nome, total_processos_outras: 2 }),
      itemLista(parteLigada, { lados: ["representado", "adversario"], total_processos: 3 }),
    ];
    if (q.get("vinculo") === "avulsa") items = items.filter((i) => !i.id_atendido);
    if (q.get("q")) items = items.filter((i) => i.nome.toLowerCase().includes(q.get("q").toLowerCase()));
    await route.fulfill({ json: { success: true, data: {
      items, total: items.length, page: 1, per_page: 20, total_pages: 1,
      has_next_page: false, has_previous_page: false,
    } } });
  });
  await page.route(/\/api\/partes\/\d+(\/.*)?$/, async (route) => {
    const req = route.request();
    const [, id, resto] = new URL(req.url()).pathname.match(/\/api\/partes\/(\d+)(\/.*)?$/);
    chamadas.push({ metodo: req.method(), caminho: resto ?? "", corpo: req.postDataJSON?.() ?? null });
    // Estagiário: a 5 é de processo fora dos seus casos (403); a 6, de um caso dele.
    if (ctx.db.user.urole === "estag_direito" && id === "5")
      return route.fulfill({ status: 403, json: { success: false, error: { message: "Acesso negado" } } });
    const base = { 5: parteSemAtendido, 6: parteLigada }[id];
    let data = { ...base, nome: id === "5" ? nome : base.nome, nomes: [{ id: 1, nome: "BF Sigla" }] };
    if (req.method() === "PUT") {
      nome = req.postDataJSON().nome ?? nome;
      data = { parte: { ...data, nome }, aviso: null };
    }
    if (resto === "/processos")
      data = { processos: [{ id_processo: 91, numero: "00000010020268130000", numero_cnj: null,
        identificacao: null, status: true, id_caso: null, unidade: "Belo Horizonte",
        polo: "passivo", lado: "adversario" }], outras: 2 };
    if (resto === "/nomes" && req.method() === "POST") {
      variacoes = [...variacoes, { id: 70 + variacoes.length, nome: req.postDataJSON().nome }];
      return route.fulfill({ status: 201, json: { success: true, data: variacoes } });
    }
    if (resto === "/nomes") data = variacoes;
    if (resto === "/auditoria")
      data = [{ id: 1, criado_em: "2026-12-07T12:00:00Z", id_usuario: 1, autor: "Admin Teste",
        unidade_id: 1, entidade: "parte", id_entidade: Number(id), origem: "tela_partes",
        acao: "criar", antes: null, depois: { nome, cnpj: base.cnpj } }];
    await route.fulfill({ json: { success: true, data } });
  });
  return { ...ctx, consultas, chamadas };
}

test("tela Partes: menu, lista mascarada, busca e filtros vão para a API", async ({ page }) => {
  const { consultas, errors } = await telaPartes(page);
  await page.goto("/processos/partes");
  // Item no menu de Processos, para todos os papéis.
  await expect(page.locator('[data-sidebar] a[href="/processos/partes"]')).not.toHaveCount(0);
  const tabela = page.getByRole("table");
  await expect(tabela.getByRole("link", { name: "Banco Fictício" })).toBeVisible();
  await expect(tabela.getByText("**.222.333/0001-**")).toBeVisible();
  await expect(tabela.getByText("11222333000181")).toHaveCount(0);
  await expect(tabela.getByText("(+2 em outras unidades)")).toBeVisible();
  await expect(tabela.getByText("Conflito?")).toBeVisible();
  await expect(page.getByRole("link", { name: /Nova parte/ })).toHaveCount(0);

  await page.getByLabel("Buscar").fill("banco");
  await expect.poll(() => consultas.at(-1)?.q).toBe("banco");
  await expect(tabela.getByText("Pessoa Teste")).toHaveCount(0);
  await page.getByRole("combobox", { name: "Vínculo" }).click();
  await page.getByRole("option", { name: "Avulsas", exact: true }).click();
  await expect.poll(() => consultas.at(-1)?.vinculo).toBe("avulsa");
  await page.getByRole("combobox", { name: "Tipo" }).click();
  await page.getByRole("option", { name: "Pessoa jurídica" }).click();
  await expect.poll(() => consultas.at(-1)?.tipo).toBe("juridica");
  await page.getByRole("combobox", { name: "Ordenar por" }).click();
  await page.getByRole("option", { name: "Nº de processos" }).click();
  await expect.poll(() => consultas.at(-1)?.ordem).toBe("processos");
  await page.getByLabel("Sem processo").check();
  await expect.poll(() => consultas.at(-1)?.sem_processo).toBe("1");
  await expect(page).toHaveURL(/q=banco/);
  expect(errors).toEqual([]);
});

test("tela Partes: ficha mostra dados, processos, variações e edita em página", async ({ page }) => {
  const { chamadas, errors } = await telaPartes(page);
  await page.goto("/processos/partes");
  await page.getByRole("table").getByRole("link", { name: "Banco Fictício" }).click();
  await expect(page).toHaveURL(/\/processos\/partes\/5$/);
  await expect(page.getByRole("heading", { name: "Banco Fictício" })).toBeVisible();
  await expect(page.getByText("11.222.333/0001-81")).toBeVisible();
  const processos = page.getByRole("list", { name: "Processos da parte" });
  await expect(processos.getByRole("link")).toHaveAttribute("href", "/processos/91");
  await expect(processos.getByText("Adversário")).toBeVisible();
  await expect(processos.getByText("Polo passivo")).toBeVisible();
  await expect(page.getByText("processos em outras unidades ou casos que você não vê")).toBeVisible();
  await expect(page.getByText("BF Sigla", { exact: true })).toBeVisible();
  await expect(page.getByText("Criou")).toBeVisible(); // histórico do admin

  await page.getByRole("link", { name: "Editar parte" }).click();
  await expect(page).toHaveURL(/\/processos\/partes\/5\/editar$/);
  await page.getByLabel("Nome", { exact: true }).fill("  Banco   Fictício S.A. ");
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect.poll(() => chamadas.filter((c) => c.metodo === "PUT").length).toBe(1);
  expect(chamadas.find((c) => c.metodo === "PUT").corpo).toEqual({ nome: "Banco Fictício S.A." });
  // Salvar volta à ficha (sem deixar o formulário no histórico), com o nome novo.
  await expect(page).toHaveURL(/\/processos\/partes\/5$/);
  await expect(page.getByRole("heading", { name: "Banco Fictício S.A." })).toBeVisible();
  expect(errors).toEqual([]);
});

test("tela Partes: ligar parte avulsa a atendido na edição, com confirmação", async ({ page }) => {
  const { chamadas, errors } = await telaPartes(page);
  await page.route(/\/api\/partes\?q=/, (route) => route.fulfill({ json: { success: true, data: [
    { id_parte: null, id_atendido: 12, nome: "Banco Fictício Atendido", tipo: "juridica", sem_triagem: false, unidade: "Nova Lima" },
    { id_parte: 6, id_atendido: 11, nome: "Pessoa Teste", tipo: "fisica", sem_triagem: false, unidade: "Belo Horizonte" },
    { id_parte: 5, id_atendido: null, nome: "Banco Fictício", tipo: "juridica", sem_triagem: false },
  ] } }));
  await page.goto("/processos/partes/5/editar");
  const dialogo = page.locator("main");
  await dialogo.getByLabel("Nome do atendido").fill("banco");
  // Só atendidos ainda sem parte podem ser ligados.
  await expect(dialogo.getByRole("button", { name: "Ligar a Banco Fictício Atendido" })).toBeVisible();
  await expect(dialogo.getByRole("button", { name: "Ligar a Pessoa Teste" })).toHaveCount(0);
  await dialogo.getByRole("button", { name: "Ligar a Banco Fictício Atendido" }).click();
  const confirmacao = page.getByRole("alertdialog");
  await expect(confirmacao).toContainText("Nova Lima");
  await confirmacao.getByRole("button", { name: "Cancelar" }).click();
  expect(chamadas.filter((c) => c.caminho === "/ligar")).toEqual([]);
  await dialogo.getByRole("button", { name: "Ligar a Banco Fictício Atendido" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Ligar", exact: true }).click();
  await expect.poll(() => chamadas.filter((c) => c.caminho === "/ligar").map((c) => c.corpo))
    .toEqual([{ id_atendido: 12 }]);
  expect(errors).toEqual([]);
});

test("tela Partes: parte já ligada não oferece ligar a atendido", async ({ page }) => {
  await telaPartes(page);
  await page.goto("/processos/partes/6/editar");
  await expect(page.getByLabel("Nome", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Nome do atendido")).toHaveCount(0);
});

test("tela Partes: estagiário não abre parte fora dos seus casos; na dele edita sem histórico", async ({ page }) => {
  const { chamadas } = await telaPartes(page, { user: { ...user, urole: "estag_direito" } });
  await page.goto("/processos/partes/5");
  await expect(page.getByText("Acesso negado").first()).toBeVisible();
  await expect(page.getByRole("heading", { name: "Banco Fictício" })).toHaveCount(0);
  await page.goto("/processos/partes/6");
  await expect(page.getByRole("heading", { name: "Pessoa Teste" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Editar parte" })).toBeVisible();
  await expect(page.getByText("Histórico")).toHaveCount(0);
  expect(chamadas.filter((c) => c.caminho === "/auditoria")).toEqual([]);
  await page.goto("/processos/partes");
  await expect(page.getByLabel("Sem processo")).toHaveCount(0);
});

test("tela Partes: em Todas as unidades a ficha não mostra o botão Editar parte", async ({ page }) => {
  const duas = [...unidades, { id: 2, nome: "Nova Lima", sigla: "NL", ativa: true }];
  await telaPartes(page, { user: { ...user, unidades: duas } });
  await page.addInitScript(() => localStorage.setItem("unidade_ativa", "todas"));
  await page.goto("/processos/partes/5");
  await expect(page.getByRole("heading", { name: "Banco Fictício" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Editar parte" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Editar parte" })).toHaveCount(0);
  // Garante que o modo está de fato ativo (o teste não passa por acaso).
  await expect(page.getByText("Todas as unidades").first()).toBeVisible();
});

// --- variações: editar, monitorar no DJEN e buscar anteriores (13/12/2026) ---
async function variacoesComDjen(page, overrides = {}) {
  const ctx = await telaPartes(page, {
    user: { ...user, tenant: { sigla: "ENS", djen_ativo: true } }, ...overrides,
  });
  const djen = [];
  let nomes = [{ id: 1, nome: "BF Sigla", monitor: null }];
  await page.route(/\/api\/partes\/5\/nomes(\/\d+)?$/, async (route) => {
    const req = route.request();
    if (req.method() === "PUT") {
      const { nome } = req.postDataJSON();
      ctx.chamadas.push({ metodo: "PUT", caminho: new URL(req.url()).pathname, corpo: { nome } });
      nomes = nomes.map((n) => ({ ...n, nome }));
    }
    await route.fulfill({ json: { success: true, data: nomes } });
  });
  await page.route(/\/api\/djen\/monitoramentos(\/.*)?$/, async (route) => {
    const req = route.request();
    const caminho = new URL(req.url()).pathname.replace("/api/djen/monitoramentos", "");
    djen.push({ metodo: req.method(), caminho, corpo: req.postDataJSON() });
    if (caminho === "/buscar")
      return route.fulfill({ json: { success: true, data: [{ status: "ok", encontradas: 3, novas: 2 }] } });
    if (req.method() === "POST")
      nomes = nomes.map((n) => ({ ...n, monitor: { id: 9, ativo: true, tribunais: req.postDataJSON().tribunais } }));
    if (req.method() === "PATCH") nomes = nomes.map((n) => ({ ...n, monitor: { ...n.monitor, ...req.postDataJSON() } }));
    await route.fulfill({ json: { success: true, data: null } });
  });
  await page.goto("/processos/partes/5");
  return { ...ctx, djen };
}

test("variações: editar sem espaços sobrando, ligar e desligar o monitoramento", async ({ page }) => {
  const { chamadas, djen, errors } = await variacoesComDjen(page);
  await page.getByRole("button", { name: "Editar BF Sigla" }).click();
  await page.getByLabel("Novo texto de BF Sigla").fill("  BF   Nova ");
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(page.getByText("BF Nova", { exact: true })).toBeVisible();
  expect(chamadas).toContainEqual({ metodo: "PUT", caminho: "/api/partes/5/nomes/1", corpo: { nome: "BF Nova" } });

  await page.getByRole("switch", { name: "Monitorar BF Nova no DJEN" }).click();
  const dialogo = page.getByRole("dialog");
  await dialogo.getByRole("button", { name: "Monitorar", exact: true }).click();
  await expect(dialogo.getByRole("alert")).toContainText("selecione ao menos um tribunal");
  expect(djen).toEqual([]);
  await dialogo.getByRole("combobox", { name: "Tribunais", exact: true }).click();
  await page.getByRole("option", { name: "TRF6", exact: true }).click();
  await page.keyboard.press("Escape");
  await dialogo.getByRole("button", { name: "Monitorar", exact: true }).click();
  await expect(page.getByRole("switch", { name: "Monitorar BF Nova no DJEN" })).toBeChecked();
  await expect(page.getByText("Monitorar no DJEN (TRF6)")).toBeVisible();
  expect(djen[0]).toEqual({ metodo: "POST", caminho: "", corpo: { tipo: "parte", valor: "BF Nova", tribunais: ["TRF6"] } });

  await page.getByRole("switch", { name: "Monitorar BF Nova no DJEN" }).click();
  await expect(page.getByRole("switch", { name: "Monitorar BF Nova no DJEN" })).not.toBeChecked();
  expect(djen[1]).toEqual({ metodo: "PATCH", caminho: "/9", corpo: { ativo: false } });

  // Religar o pausado retoma o mesmo monitor (incluir de novo seria recusado).
  await page.getByRole("switch", { name: "Monitorar BF Nova no DJEN" }).click();
  await dialogo.getByRole("button", { name: "Monitorar", exact: true }).click();
  await expect(page.getByRole("switch", { name: "Monitorar BF Nova no DJEN" })).toBeChecked();
  expect(djen[2]).toEqual({ metodo: "PATCH", caminho: "/9", corpo: { ativo: true, tribunais: ["TRF6"] } });
  expect(errors).toEqual([]);
});

for (const [caso, emB, esperado] of [
  ["sem monitor em B inclui em B", null, { metodo: "POST", caminho: "", corpo: { tipo: "parte", valor: "BF Sigla", tribunais: ["TJMG", "TRF6"] }, unidade: "2" }],
  ["pausado em B retoma o de B", { id: 12, ativo: false, tribunais: ["TRT3"] }, { metodo: "PATCH", caminho: "/12", corpo: { ativo: true, tribunais: ["TJMG", "TRF6"] }, unidade: "2" }],
  ["ativo em B não grava nada", { id: 12, ativo: true, tribunais: ["TRT3"] }, null],
]) test(`variações: ligar depois de trocar de unidade no diálogo, ${caso}; o de A fica como estava`, async ({ page }) => {
  const duas = [...unidades, { id: 2, nome: "Nova Lima", sigla: "NL", ativa: true }];
  const { errors } = await variacoesComDjen(page, { user: { ...user, unidades: duas, tenant: { sigla: "ENS", djen_ativo: true } } });
  // A lista de variações traz o monitor da unidade do header.
  const monitores = { "1": { id: 9, ativo: false, tribunais: ["TJMG"] }, "2": emB };
  const escritas = [];
  await page.route(/\/api\/partes\/5\/nomes$/, (route) => route.fulfill({ json: { success: true,
    data: [{ id: 1, nome: "BF Sigla", monitor: monitores[route.request().headers()["x-unidade-id"]] }] } }));
  await page.route(/\/api\/djen\/monitoramentos(\/\d+)?$/, async (route) => {
    const req = route.request();
    if (req.method() === "GET") return route.fallback();
    escritas.push({ metodo: req.method(), caminho: new URL(req.url()).pathname.replace("/api/djen/monitoramentos", ""),
      corpo: req.postDataJSON(), unidade: req.headers()["x-unidade-id"] });
    await route.fulfill({ status: req.method() === "POST" ? 201 : 200, json: { success: true, data: null } });
  });
  await page.reload();
  await page.getByRole("switch", { name: "Monitorar BF Sigla no DJEN" }).click();
  const dialogo = page.getByRole("dialog");
  await dialogo.getByLabel("Unidade ativa").click();
  await page.getByRole("option", { name: "Nova Lima" }).click();
  const tribunais = dialogo.getByRole("combobox", { name: "Tribunais", exact: true });
  await tribunais.click();
  await page.getByRole("option", { name: "TRF6", exact: true }).click();
  await page.keyboard.press("Escape");
  await dialogo.getByRole("button", { name: "Monitorar", exact: true }).click();
  await expect(dialogo).toHaveCount(0);
  expect(escritas).toEqual(esperado ? [esperado] : []);
  // Nada vai para o monitor 9, da unidade A.
  expect(escritas.some((e) => e.caminho === "/9")).toBe(false);
  expect(errors).toEqual([]);
});

for (const acao of ["incluir", "editar"]) test(`variações: resposta atrasada ao ${acao} variação na unidade A não decide o monitor da B`, async ({ page }) => {
  const duas = [...unidades, { id: 2, nome: "Nova Lima", sigla: "NL", ativa: true }];
  const { errors } = await variacoesComDjen(page, { user: { ...user, unidades: duas, tenant: { sigla: "ENS", djen_ativo: true } } });
  // A tem o monitor 9 pausado; B não tem monitor.
  const monitores = { "1": { id: 9, ativo: false, tribunais: ["TJMG"] }, "2": null };
  const lista = (unidade) => [{ id: 1, nome: "BF Sigla", monitor: monitores[unidade] }, { id: 2, nome: "BF Nova", monitor: null }];
  const segura = Promise.withResolvers();
  const escritas = [];
  let gravou = false;
  await page.route(/\/api\/partes\/5\/nomes(\/\d+)?$/, async (route) => {
    const req = route.request(), unidade = req.headers()["x-unidade-id"];
    if (req.method() === "GET") return route.fulfill({ json: { success: true, data: lista(unidade).slice(0, gravou ? 2 : 1) } });
    gravou = true;
    await segura.promise;
    await route.fulfill({ json: { success: true, data: lista(unidade) } });
  });
  await page.route(/\/api\/djen\/monitoramentos(\/\d+)?$/, async (route) => {
    const req = route.request();
    if (req.method() === "GET") return route.fallback();
    escritas.push({ metodo: req.method(), caminho: new URL(req.url()).pathname.replace("/api/djen/monitoramentos", ""),
      unidade: req.headers()["x-unidade-id"] });
    await route.fulfill({ status: req.method() === "POST" ? 201 : 200, json: { success: true, data: null } });
  });
  await page.reload();
  await expect(page.getByRole("switch", { name: "Monitorar BF Sigla no DJEN" })).toBeVisible();
  if (acao === "incluir") {
    await page.getByLabel("Nova variação do nome").fill("BF Nova");
    await page.getByLabel("Nova variação do nome").press("Enter");
  } else {
    await page.getByRole("button", { name: "Editar BF Sigla" }).click();
    await page.getByLabel("Novo texto de BF Sigla").fill("BF Sigla");
    await page.getByRole("button", { name: "Salvar" }).click();
  }
  // Troca para B com o envio de A pendente; a lista de B chega antes.
  await page.getByLabel("Unidade ativa").first().click();
  await page.getByRole("option", { name: "Nova Lima" }).click();
  await expect.poll(() => gravou).toBe(true);
  segura.resolve();
  // Descartada a resposta de A, a lista é a de B (recarregada), com a variação gravada.
  await expect(page.getByText("BF Nova", { exact: true })).toBeVisible();
  await expect(page.getByRole("switch", { name: "Monitorar BF Sigla no DJEN" })).not.toBeChecked();
  await page.getByRole("switch", { name: "Monitorar BF Sigla no DJEN" }).click();
  const dialogo = page.getByRole("dialog");
  await dialogo.getByRole("combobox", { name: "Tribunais", exact: true }).click();
  await page.getByRole("option", { name: "TJMG", exact: true }).click();
  await page.keyboard.press("Escape");
  await dialogo.getByRole("button", { name: "Monitorar", exact: true }).click();
  await expect(dialogo).toHaveCount(0);
  // Inclui em B; o monitor 9, de A, não é tocado.
  expect(escritas).toEqual([{ metodo: "POST", caminho: "", unidade: "2" }]);
  expect(errors).toEqual([]);
});

test("variações: monitorada edita com aviso, recusa conflito e não remove", async ({ page }) => {
  const { errors } = await variacoesComDjen(page);
  const monitor = { id: 9, ativo: true, tribunais: ["TRF6"] };
  let nomes = [{ id: 1, nome: "BF Sigla", monitor }];
  const puts = [];
  await page.route(/\/api\/partes\/5\/nomes(\/\d+)?$/, async (route) => {
    const req = route.request();
    if (req.method() === "DELETE")
      return route.fulfill({ status: 400, json: { success: false, error: {
        message: "Esta variação é monitorada no DJEN: o monitoramento precisa ser desligado antes" } } });
    if (req.method() === "PUT") {
      const { nome } = req.postDataJSON();
      puts.push(nome);
      if (nome === "BF Outra")
        return route.fulfill({ status: 409, json: { success: false, error: {
          message: "O nome novo já tem monitoramento próprio no DJEN" } } });
      nomes = [{ id: 1, nome, monitor }];
    }
    await route.fulfill({ json: { success: true, data: nomes } });
  });
  await page.reload();

  await page.getByRole("button", { name: "Editar BF Sigla" }).click();
  await expect(page.getByText("O monitoramento no DJEN seguirá o nome novo.")).toBeVisible();
  await page.getByLabel("Novo texto de BF Sigla").fill("BF Outra");
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(page.getByText("O nome novo já tem monitoramento próprio no DJEN")).toBeVisible();
  await expect(page.getByLabel("Novo texto de BF Sigla")).toHaveValue("BF Outra");

  await page.getByLabel("Novo texto de BF Sigla").fill("BF Nova");
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(page.getByRole("switch", { name: "Monitorar BF Nova no DJEN" })).toBeChecked();
  expect(puts).toEqual(["BF Outra", "BF Nova"]);

  await page.getByRole("button", { name: "Remover BF Nova" }).click();
  await expect(page.getByText("Esta variação é monitorada no DJEN")).toBeVisible();
  await expect(page.getByText("BF Nova", { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});

test("variações: buscar publicações anteriores fatia o período e não cadastra nada", async ({ page }) => {
  const { djen, errors } = await variacoesComDjen(page);
  await page.getByRole("button", { name: "Buscar publicações anteriores de BF Sigla" }).click();
  const dialogo = page.getByRole("dialog");
  await dialogo.getByLabel("De").fill("2026-01-01");
  await dialogo.getByLabel("Até").fill("2026-03-01");
  await dialogo.getByRole("button", { name: "Buscar" }).click();
  await expect(dialogo.getByText("6 publicações encontradas, 4 novas no acervo, 2 já estavam lá, nenhum vínculo novo com processo nesta busca.")).toBeVisible();
  expect(djen.map((c) => [c.caminho, c.corpo.de, c.corpo.ate])).toEqual([
    ["/buscar", "2026-01-01", "2026-01-30"],
    ["/buscar", "2026-01-31", "2026-03-01"],
  ]);
  expect(djen.every((c) => c.corpo.tipo === "parte" && c.corpo.valor === "BF Sigla")).toBe(true);
  await expect(dialogo.getByRole("link", { name: "Ver no acervo" })).toHaveAttribute(
    "href", "/djen?nome_parte=BF+Sigla&inicio=2026-01-01&fim=2026-03-01");
  expect(errors).toEqual([]);
});

test("variações: busca anterior lista os períodos com falha e repete só eles", async ({ page }) => {
  const { djen, errors } = await variacoesComDjen(page);
  let falhar = true;
  await page.route(/\/api\/djen\/monitoramentos\/buscar$/, async (route) => {
    const corpo = route.request().postDataJSON();
    djen.push({ caminho: "/buscar", corpo });
    const erro = falhar && corpo.de === "2026-01-31";
    await route.fulfill({ json: { success: true, data: [{ status: erro ? "erro" : "ok", encontradas: erro ? 0 : 1, novas: erro ? 0 : 1 }] } });
  });
  await page.getByRole("button", { name: "Buscar publicações anteriores de BF Sigla" }).click();
  const dialogo = page.getByRole("dialog");
  await dialogo.getByLabel("De").fill("2026-01-01");
  await dialogo.getByLabel("Até").fill("2026-03-31");
  await dialogo.getByRole("button", { name: "Buscar" }).click();
  const falhas = dialogo.getByRole("list", { name: "Períodos com falha" });
  await expect(falhas).toHaveText("31/01/2026 a 01/03/2026");
  expect(djen.length).toBe(3);
  falhar = false;
  // Datas atuais inválidas não travam a repetição: ela usa o período que falhou.
  await dialogo.getByLabel("De").fill("2026-04-10");
  await dialogo.getByLabel("Até").fill("2026-04-01");
  await expect(dialogo.getByText("O fim do período vem antes do início.")).toBeVisible();
  await dialogo.getByRole("button", { name: "Repetir só este período" }).click();
  await expect(falhas).toHaveCount(0);
  expect(djen.slice(3).map((c) => [c.corpo.de, c.corpo.ate])).toEqual([["2026-01-31", "2026-03-01"]]);
  expect(errors).toEqual([]);
});

test("variações: Ver no acervo volta para a unidade em que a busca rodou", async ({ page }) => {
  const duas = [...unidades, { id: 2, nome: "Nova Lima", sigla: "NL", ativa: true }];
  const { djen, errors } = await variacoesComDjen(page, {
    user: { ...user, tenant: { sigla: "ENS", djen_ativo: true }, unidades: duas },
  });
  let soltar;
  const espera = new Promise((r) => (soltar = r));
  await page.route(/\/api\/djen\/monitoramentos\/buscar$/, async (route) => {
    const corpo = route.request().postDataJSON();
    djen.push({ caminho: "/buscar", corpo, unidade: route.request().headers()["x-unidade-id"] });
    if (corpo.de === "2026-01-01") await espera;
    await route.fulfill({ json: { success: true, data: [{ status: "ok", encontradas: 1, novas: 1, vinculadas: 0 }] } });
  });
  await page.getByRole("button", { name: "Buscar publicações anteriores de BF Sigla" }).click();
  const dialogo = page.getByRole("dialog");
  await dialogo.getByLabel("De", { exact: true }).fill("2026-01-01");
  await dialogo.getByLabel("Até", { exact: true }).fill("2026-03-01");
  await dialogo.getByRole("button", { name: "Buscar" }).click();
  await expect.poll(() => djen.length).toBe(1);
  // Troca a unidade ativa no meio da busca.
  await dialogo.getByLabel("Unidade ativa").click();
  await page.getByRole("option", { name: "Nova Lima" }).click();
  soltar();
  await expect(dialogo.getByText(/^2 publicações encontradas/)).toBeVisible();
  expect(djen.map((c) => c.corpo.unidade_id)).toEqual([1, 1]);
  const acervo = [];
  page.on("request", (req) => {
    if (/\/api\/djen\/acervo\?/.test(req.url())) acervo.push(req.headers()["x-unidade-id"]);
  });
  // O hover pré-carrega a página; o acervo não pode sair com a unidade trocada.
  await dialogo.getByRole("link", { name: "Ver no acervo" }).hover();
  await page.waitForTimeout(300); // tempo para o preload por hover disparar, se existir
  await dialogo.getByRole("link", { name: "Ver no acervo" }).click();
  await expect(page).toHaveURL(/\/djen\?nome_parte=BF\+Sigla/);
  expect(await page.evaluate(() => localStorage.getItem("unidade_ativa"))).toBe("1");
  await expect.poll(() => acervo.length).toBeGreaterThan(0);
  expect(acervo).not.toContain("2");
  expect(errors.filter((e) => !/acervo/i.test(e))).toEqual([]);
});

test("variações: busca anterior sem resultado não oferece Ver no acervo", async ({ page }) => {
  const { djen, errors } = await variacoesComDjen(page);
  await page.route(/\/api\/djen\/monitoramentos\/buscar$/, async (route) => {
    djen.push({ caminho: "/buscar", corpo: route.request().postDataJSON() });
    await route.fulfill({ json: { success: true, data: [{ status: "ok", encontradas: 0, novas: 0, vinculadas: 0 }] } });
  });
  await page.getByRole("button", { name: "Buscar publicações anteriores de BF Sigla" }).click();
  const dialogo = page.getByRole("dialog");
  await dialogo.getByLabel("De").fill("2026-01-01");
  await dialogo.getByLabel("Até").fill("2026-01-20");
  await dialogo.getByRole("button", { name: "Buscar" }).click();
  await expect(dialogo.getByText("Nenhuma publicação no período.", { exact: true })).toBeVisible();
  await expect(dialogo.getByRole("link", { name: "Ver no acervo" })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("variações: sem DJEN para o usuário, não há chave nem busca", async ({ page }) => {
  await telaPartes(page);
  await page.goto("/processos/partes/5");
  await expect(page.getByText("BF Sigla", { exact: true })).toBeVisible();
  await expect(page.getByRole("switch")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /Buscar publicações anteriores/ })).toHaveCount(0);
});

test("tela Partes: admin inativa pela chave com aviso e reativa sem confirmar", async ({ page }) => {
  const { chamadas, errors } = await telaPartes(page);
  await page.goto("/processos/partes");
  const linha = page.getByRole("row", { name: /Banco Fictício/ });
  await expect(linha.getByRole("link", { name: "Editar parte" })).toHaveAttribute(
    "href", "/processos/partes/5/editar");
  await linha.getByRole("switch", { name: "Inativar Banco Fictício" }).click();
  const confirmacao = page.getByRole("alertdialog");
  await expect(confirmacao).toContainText("deixa de ser oferecida ao cadastrar processos");
  await confirmacao.getByRole("button", { name: "Cancelar" }).click();
  expect(chamadas.filter((c) => c.metodo === "PUT")).toEqual([]);
  await linha.getByRole("switch", { name: "Inativar Banco Fictício" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Inativar" }).click();
  await expect.poll(() => chamadas.filter((c) => c.metodo === "PUT").map((c) => c.corpo))
    .toEqual([{ ativo: false }]);
  expect(errors).toEqual([]);
});

test("tela Partes: quem não é admin não vê a chave", async ({ page }) => {
  await telaPartes(page, { user: { ...user, urole: "orient" } });
  await page.goto("/processos/partes");
  await expect(page.getByRole("row", { name: /Banco Fictício/ })).toContainText("Ativa");
  await expect(page.getByRole("switch")).toHaveCount(0);
});

test("editar parte: CPF ou CNPJ conforme o tipo, nunca os dois", async ({ page }) => {
  const { chamadas, errors } = await telaPartes(page);
  await page.goto("/processos/partes/5/editar");
  // Pessoa jurídica: só CNPJ.
  await expect(page.getByLabel("CNPJ")).toHaveValue("11222333000181");
  await expect(page.getByLabel("CPF")).toHaveCount(0);
  await page.getByRole("combobox", { name: "Tipo da parte" }).click();
  await page.getByRole("option", { name: "Pessoa física" }).click();
  await expect(page.getByRole("alert")).toContainText("Pessoa física não tem CNPJ");
  await expect(page.getByRole("button", { name: "Salvar" })).toBeDisabled();
  await page.getByLabel("CNPJ").fill("");
  await expect(page.getByLabel("CNPJ")).toHaveCount(0);
  await page.getByLabel("CPF").fill("529.982.247-25");
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect.poll(() => chamadas.filter((c) => c.metodo === "PUT").map((c) => c.corpo))
    .toEqual([{ tipo: "fisica", cpf: "529.982.247-25", cnpj: null }]);
  expect(errors).toEqual([]);
});

test("editar parte: cadastro antigo em conflito salva nome e obs; trocar documento continua recusado", async ({ page }) => {
  const { errors } = await telaPartes(page);
  const legados = {
    7: { ...parteLigada, id: 7, tipo: "juridica", nome: "Empresa Antiga", cpf: "52998224725", cnpj: "11222333000181" },
    8: { ...parteLigada, id: 8, tipo: "fisica", nome: "Pessoa Antiga", cpf: null, cnpj: "11222333000181" },
  };
  const puts = [];
  await page.route(/\/api\/partes\/[78]$/, async (route) => {
    const req = route.request();
    const parte = legados[new URL(req.url()).pathname.split("/").pop()];
    if (req.method() === "PUT") puts.push(req.postDataJSON());
    await route.fulfill({ json: { success: true, data: req.method() === "PUT" ? { parte, aviso: null } : parte } });
  });

  await page.goto("/processos/partes/7/editar");
  await expect(page.getByRole("status").filter({ hasText: "Cadastro antigo" })).toContainText("não os dois");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.getByLabel("Nome", { exact: true }).fill("Empresa Antiga Ltda");
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect.poll(() => puts).toEqual([{ nome: "Empresa Antiga Ltda" }]);

  await page.goto("/processos/partes/8/editar");
  await expect(page.getByRole("status").filter({ hasText: "Cadastro antigo" })).toContainText("Pessoa física não tem CNPJ");
  await page.getByLabel("Observações").fill("Conferir documento");
  await expect(page.getByRole("button", { name: "Salvar" })).toBeEnabled();
  // Mexer no documento sem resolver o conflito: volta a travar.
  await page.getByLabel("CNPJ").fill("11.444.777/0001-61");
  await expect(page.getByRole("alert")).toContainText("Pessoa física não tem CNPJ");
  await expect(page.getByRole("button", { name: "Salvar" })).toBeDisabled();
  await page.getByLabel("CNPJ").fill("11222333000181");
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect.poll(() => puts.length).toBe(2);
  expect(puts[1]).toEqual({ obs: "Conferir documento" });
  expect(errors).toEqual([]);
});

test("atendidos: admin inativa pela chave com o aviso e reativa sem confirmar", async ({ page }) => {
  const { errors } = await setup(page);
  const chamadas = [];
  let status = 1;
  await page.route(/\/api\/atendido\?/, (r) => r.fulfill({ json: { success: true, data: {
    items: [{ ...atendido, status, is_assistido: false }], total: 1, page: 1, per_page: 20, total_pages: 1 } } }));
  await page.route(/\/api\/atendido\/11(\/reativar)?$/, (r) => {
    chamadas.push(r.request().method());
    status = r.request().method() === "DELETE" ? 0 : 1;
    return r.fulfill({ json: { success: true, data: null } });
  });
  await page.goto("/plantao/atendidos-assistidos?show_inactive=true");
  const linha = page.getByRole("row", { name: /Pessoa Teste/ });
  await expect(linha.getByTitle("Desativar")).toHaveCount(0);
  await linha.getByRole("switch", { name: "Inativar Pessoa Teste" }).click();
  await expect(page.getByRole("alertdialog")).toContainText(
    "O atendido/assistido será inativado. Você poderá reativá-lo depois exibindo os registros inativos.");
  await page.getByRole("alertdialog").getByRole("button", { name: "Inativar" }).click();
  await expect(linha.getByRole("switch", { name: "Reativar Pessoa Teste" })).not.toBeChecked();
  await linha.getByRole("switch", { name: "Reativar Pessoa Teste" }).click();
  await expect(linha.getByRole("switch", { name: "Inativar Pessoa Teste" })).toBeChecked();
  expect(chamadas).toEqual(["DELETE", "POST"]);
  expect(errors).toEqual([]);
});

test("atendidos: quem não é admin vê o status sem a chave", async ({ page }) => {
  await setup(page, { user: { ...user, urole: "orient" } });
  await page.route(/\/api\/atendido\?/, (r) => r.fulfill({ json: { success: true, data: {
    items: [{ ...atendido, status: 1, is_assistido: false }], total: 1, page: 1, per_page: 20, total_pages: 1 } } }));
  await page.goto("/plantao/atendidos-assistidos");
  await expect(page.getByRole("row", { name: /Pessoa Teste/ })).toBeVisible();
  await expect(page.getByRole("switch")).toHaveCount(0);
});

test('DJEN: monitorados segue a unidade ativa; em Todas lista as duas e só consulta', async ({ page }) => {
  const duas = [...unidades, { id: 2, nome: 'Nova Lima', sigla: 'NL', ativa: true }];
  await setup(page, { user: { ...user, unidades: duas, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const base = { tipo: 'oab', tribunais: [], ativo: true, automatico: false, ultimo_sucesso: null };
  const todos = [{ ...base, id: 1, valor: '111111/MG', unidade_id: 1 },
    { ...base, id: 2, valor: '222222/MG', unidade_id: 2 }];
  const unidadesPedidas = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const req = route.request();
    const ativa = req.headers()['x-unidade-id'];
    if (req.url().includes('/logs'))
      return route.fulfill({ json: { success: true, data: { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } } });
    unidadesPedidas.push(ativa);
    // Como a API: uma unidade, ou todas as do usuário.
    const itens = ativa === 'todas' ? todos : todos.filter(i => String(i.unidade_id) === ativa);
    await route.fulfill({ json: { success: true, data: paginaMonitor(itens, req.url()) } });
  });
  const lista = page.locator('section').filter({ hasText: 'Cada item usa a própria unidade' });
  await page.goto('/djen/monitoramento?aba=monitorados&tipo=oab');
  await expect(lista.getByText('1 item · 1 ativos')).toBeVisible();
  await expect(lista.getByText('111111/MG', { exact: true })).toBeVisible();
  await expect(lista.getByText('222222/MG', { exact: true })).toHaveCount(0);
  expect(unidadesPedidas.at(-1)).toBe('1');

  await page.getByLabel('Unidade ativa').first().click();
  await page.getByRole('option', { name: 'Nova Lima' }).click();
  await expect(lista.getByText('222222/MG', { exact: true })).toBeVisible();
  await expect(lista.getByText('111111/MG', { exact: true })).toHaveCount(0);
  expect(unidadesPedidas.at(-1)).toBe('2');

  await page.getByLabel('Unidade ativa').first().click();
  await page.getByRole('option', { name: 'Todas as unidades' }).click();
  await expect(lista.getByText('2 itens · 2 ativos')).toBeVisible();
  await expect(lista.getByText('111111/MG', { exact: true })).toBeVisible();
  await expect(lista.getByText('222222/MG', { exact: true })).toBeVisible();
  expect(unidadesPedidas.at(-1)).toBe('todas');
  // "Todas" é só consulta: nada que grave fica habilitado.
  for (const nome of ['Pausar', 'Remover', 'Buscar itens ativos'])
    for (const botao of await lista.getByRole('button', { name: nome, exact: true }).all())
      await expect(botao).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Adicionar ao monitoramento', exact: true })).toBeDisabled();
  await expect(page.getByText('Escolha uma unidade em “Unidade ativa” para adicionar.')).toBeVisible();

  // Sem `aba`, "Todas" abre Monitorados; a busca manual pede uma unidade.
  await page.addInitScript(() => localStorage.setItem('unidade_ativa', 'todas'));
  await page.goto('/djen/monitoramento');
  const secoes = page.getByRole('navigation', { name: 'Seções do DJEN' });
  await expect(secoes.getByRole('link', { name: 'Monitorados' })).toHaveAttribute('aria-current', 'page');
  await secoes.getByRole('link', { name: 'Buscar agora' }).click();
  await expect(page).toHaveURL(/\/escolher-unidade\?de=/);
});

test('DJEN: monitorados pagina os três tipos e mostra o contador', async ({ page }) => {
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const valores = { oab: n => `${100000 + n}/MG`, parte: n => `PARTE ${String(n).padStart(2, '0')}`,
    processo: n => `0000${String(n).padStart(3, '0')}0020268130001` };
  const qtd = { oab: 25, parte: 21, processo: 23 };
  const items = Object.entries(qtd).flatMap(([tipo, n]) => Array.from({ length: n }, (_, i) => ({
    tipo, valor: valores[tipo](i + 1), tribunais: [], ativo: i !== 0, automatico: false,
    unidade_id: 1, ultimo_sucesso: null }))).map((item, i) => ({ ...item, id: i + 1 }));
  const pedidos = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const url = route.request().url();
    if (!url.includes('/logs')) pedidos.push(new URL(url).search);
    const data = url.includes('/logs') ? { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 }
      : paginaMonitor(items, url);
    await route.fulfill({ json: { success: true, data } });
  });
  const lista = page.locator('section').filter({ hasText: 'Cada item usa a própria unidade' });
  const tipos = page.getByRole('navigation', { name: 'Tipos monitorados' });
  for (const [tipo, rotulo] of [['oab', 'OAB'], ['parte', 'Nome da parte'], ['processo', 'Número do processo']]) {
    await page.goto('/djen/monitoramento?aba=monitorados');
    const link = tipos.getByRole('link', { name: new RegExp(`^${rotulo}`) });
    await expect(link).toContainText(String(qtd[tipo]));
    await link.click();
    await expect(page).toHaveURL(new RegExp(`aba=monitorados&tipo=${tipo}$`));
    await expect(lista.getByText(`${qtd[tipo]} itens · ${qtd[tipo] - 1} ativos`)).toBeVisible();
    await expect(lista.getByRole('button', { name: 'Remover', exact: true })).toHaveCount(20);
    await expect(lista.getByText(`Mostrando 1 a 20 de ${qtd[tipo]} resultados`)).toBeVisible();
    // Repete o clique se ele chegar antes da hidratação (botão ainda sem handler).
    await expect(async () => {
      if (!page.url().includes('page=2'))
        await lista.getByRole('button', { name: 'Próxima página' }).click({ timeout: 2000 });
      await expect(page).toHaveURL(new RegExp(`aba=monitorados&tipo=${tipo}&page=2$`), { timeout: 2000 });
    }).toPass();
    await expect(lista.getByRole('button', { name: 'Remover', exact: true })).toHaveCount(qtd[tipo] - 20);
    const ultimo = items.filter(i => i.tipo === tipo).at(-1);
    await expect(lista.getByText(tipo === 'processo' ? '0000023-00.2026.8.13.0001' : ultimo.valor, { exact: true })).toBeVisible();
    await expect(lista.getByRole('button', { name: 'Próxima página' })).toBeDisabled();
    expect(pedidos.at(-1)).toBe(`?page=2&tipo=${tipo}`);
  }
});

test('DJEN: monitorados filtra no servidor pela URL e volta à primeira página', async ({ page }) => {
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const items = [
    { tipo: 'parte', valor: 'MARIA SOUZA', parte: null },
    { tipo: 'parte', valor: 'JOAO LIMA', parte: { id_parte: 7, nome: 'João Lima', ativo: true }, ativo: false },
    { tipo: 'processo', valor: '00000010020268130001', automatico: true },
    { tipo: 'processo', valor: '00000020020268130001' },
  ].map((i, n) => ({ tribunais: [], ativo: true, automatico: false, unidade_id: 1, ultimo_sucesso: null, ...i, id: n + 1 }));
  const pedidos = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const url = route.request().url();
    if (!url.includes('/logs')) pedidos.push(new URL(url).searchParams);
    // O servidor filtra; os totais das abas de tipo não mudam.
    const q = new URL(url).searchParams;
    const filtrados = items.filter(i => i.tipo === q.get('tipo')
      && (!q.get('ativo') || String(i.ativo) === q.get('ativo'))
      && (!q.get('q') || i.valor.toLowerCase().includes(q.get('q').toLowerCase()))
      && (!q.get('sem_parte') || !i.parte) && (!q.get('automatico') || i.automatico));
    const data = url.includes('/logs') ? { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 }
      : { ...paginaMonitor(items, url), items: filtrados, total: filtrados.length };
    await route.fulfill({ json: { success: true, data } });
  });
  const lista = page.locator('section').filter({ hasText: 'Cada item usa a própria unidade' });
  const tipos = page.getByRole('navigation', { name: 'Tipos monitorados' });
  await page.goto('/djen/monitoramento?aba=monitorados&tipo=parte&page=2');
  // Repete se a digitação chegar antes da hidratação (campo ainda sem handler).
  await expect(async () => {
    await page.getByLabel('Procurar').fill('maria');
    await expect(page).toHaveURL(/aba=monitorados&tipo=parte&q=maria$/, { timeout: 2000 });
  }).toPass();
  expect(Object.fromEntries(pedidos.at(-1))).toEqual({ page: '1', tipo: 'parte', q: 'maria' });
  await expect(lista.getByText('MARIA SOUZA', { exact: true })).toBeVisible();
  await expect(lista.getByText('JOAO LIMA', { exact: true })).toHaveCount(0);
  await expect(lista.getByText('1 de 2 itens · 1 ativos')).toBeVisible();
  await expect(tipos.getByRole('link', { name: /^Nome da parte/ })).toContainText('2');

  await page.getByLabel('Procurar').fill('');
  await expect(page).toHaveURL(/aba=monitorados&tipo=parte$/);
  await page.getByRole('combobox', { name: 'Situação' }).click();
  await page.getByRole('option', { name: 'Pausado' }).click();
  await expect(page).toHaveURL(/tipo=parte&ativo=false$/);
  await expect(lista.getByText('JOAO LIMA', { exact: true })).toBeVisible();
  await page.getByLabel('Sem parte').check();
  await expect(page).toHaveURL(/ativo=false&sem_parte=1$/);
  await expect(lista.getByText('Nenhum item com estes filtros.', { exact: true })).toBeVisible();
  // O resumo é região de anúncio: o leitor de tela ouve a contagem e o vazio.
  await expect(lista.getByRole('status')).toContainText('0 de 2 itens');
  await expect(lista.getByRole('status')).toContainText('Nenhum item com estes filtros.');

  // Trocar de tipo limpa os filtros; processos filtram pelo cadastro automático.
  await tipos.getByRole('link', { name: /^Número do processo/ }).click();
  await expect(page).toHaveURL(/aba=monitorados&tipo=processo$/);
  await expect(page.getByRole('combobox', { name: 'Situação' })).toHaveText('Todos');
  await expect(page.getByLabel('Sem parte')).toHaveCount(0);
  await page.getByLabel('Cadastro automático').check();
  await expect(page).toHaveURL(/tipo=processo&automatico=1$/);
  await expect(lista.getByText('0000001-00.2026.8.13.0001', { exact: true })).toBeVisible();
  await expect(lista.getByText('0000002-00.2026.8.13.0001', { exact: true })).toHaveCount(0);
  await page.goto('/djen/monitoramento?aba=monitorados&tipo=oab');
  await expect(page.getByLabel('Procurar')).toBeVisible();
  await expect(page.getByLabel('Cadastro automático')).toHaveCount(0);
});

test('DJEN: filtros de monitorados somam mudanças rápidas, sobrevivem às ações e cabem em 390 px', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const items = [
    { tipo: 'parte', valor: 'MARIA SOUZA', parte: null },
    { tipo: 'parte', valor: 'JOAO SILVA', parte: null, ativo: false },
    { tipo: 'parte', valor: 'ANA SANTOS', parte: { id_parte: 7, nome: 'Ana Santos', ativo: true }, ativo: false },
    { tipo: 'processo', valor: '00000010020268130001', automatico: true },
  ].map((i, n) => ({ tribunais: [], ativo: true, automatico: false, unidade_id: 1, ultimo_sucesso: null, ...i, id: n + 1 }));
  const pedidos = [];
  let atraso = 0, tipoLento = null;
  await page.route('**/api/djen/monitoramentos**', async route => {
    const req = route.request(), url = req.url();
    if (req.method() !== 'GET') return route.fulfill({ json: { success: true, data: null } });
    if (url.includes('/logs'))
      return route.fulfill({ json: { success: true, data: { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } } });
    const q = new URL(url).searchParams;
    pedidos.push(q);
    const espera = q.get('tipo') === tipoLento ? 1200 : atraso;
    if (espera) await new Promise(r => setTimeout(r, espera));
    const filtrados = items.filter(i => i.tipo === q.get('tipo')
      && (!q.get('ativo') || String(i.ativo) === q.get('ativo'))
      && (!q.get('q') || i.valor.toLowerCase().includes(q.get('q').toLowerCase()))
      && (!q.get('sem_parte') || !i.parte) && (!q.get('automatico') || i.automatico));
    await route.fulfill({ json: { success: true, data: { ...paginaMonitor(items, url), items: filtrados, total: filtrados.length } } });
  });
  const lista = page.locator('section').filter({ hasText: 'Cada item usa a própria unidade' });
  const tipos = page.getByRole('navigation', { name: 'Tipos monitorados' });
  await page.goto('/djen/monitoramento?aba=monitorados&tipo=parte');
  const procurar = page.getByLabel('Procurar');
  await expect(async () => {
    await procurar.fill('maria');
    await expect(page).toHaveURL(/tipo=parte&q=maria$/, { timeout: 2000 });
  }).toPass();
  // Em 390 px o campo ocupa a linha e não se sobrepõe à Situação.
  const [campo, situacao] = [await procurar.boundingBox(), await page.getByRole('combobox', { name: 'Situação' }).boundingBox()];
  expect(campo.width).toBeGreaterThan(250);
  expect(campo.y + campo.height).toBeLessThanOrEqual(situacao.y);

  // Uma mudança feita com a anterior ainda carregando soma-se a ela.
  atraso = 1200;
  await procurar.fill('o');
  await expect.poll(() => pedidos.at(-1).get('q')).toBe('o');
  await page.getByRole('combobox', { name: 'Situação' }).click();
  await page.getByRole('option', { name: 'Pausado' }).click();
  await expect(page).toHaveURL(/tipo=parte&q=o&ativo=false$/);
  await expect(lista.getByText('JOAO SILVA', { exact: true })).toBeVisible();
  await expect(lista.getByText('ANA SANTOS', { exact: true })).toBeVisible();
  await expect(lista.getByText('MARIA SOUZA', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('combobox', { name: 'Situação' })).toHaveText('Pausado');

  // Ação na linha com filtro ainda carregando: a lista recarrega com todos os filtros.
  const n = pedidos.length;
  await page.getByLabel('Sem parte').check();
  await expect.poll(() => pedidos.length).toBeGreaterThan(n);
  await lista.getByRole('button', { name: 'Retomar' }).first().click();
  await expect(page).toHaveURL(/tipo=parte&q=o&ativo=false&sem_parte=1$/);
  await expect(page.getByLabel('Sem parte')).toBeChecked();
  await expect(lista.getByText('ANA SANTOS', { exact: true })).toHaveCount(0);
  await expect(lista.getByText('JOAO SILVA', { exact: true })).toBeVisible();
  expect(Object.fromEntries(pedidos.at(-1))).toEqual({ page: '1', tipo: 'parte', q: 'o', ativo: 'false', sem_parte: '1' });

  // Trocar de tipo com o filtro ainda carregando não deixa caixa marcada sem filtro.
  atraso = 0;
  await tipos.getByRole('link', { name: /^Número do processo/ }).click();
  await expect(page).toHaveURL(/aba=monitorados&tipo=processo$/);
  atraso = 1200;
  await page.getByLabel('Cadastro automático').check();
  await expect.poll(() => pedidos.at(-1).get('automatico')).toBe('1');
  await tipos.getByRole('link', { name: /^Nome da parte/ }).click();
  await expect(page).toHaveURL(/aba=monitorados&tipo=parte$/);
  await expect(page.getByLabel('Sem parte')).not.toBeChecked();
  await expect(procurar).toHaveValue('');
  await expect(lista.getByText('MARIA SOUZA', { exact: true })).toBeVisible();

  // Busca digitada e troca de tipo antes do debounce, com o tipo novo lento: a troca
  // vence, e a busca vencida no meio dela não a cancela.
  atraso = 0;
  tipoLento = 'processo';
  const antes = pedidos.length;
  await procurar.fill('omega');
  await tipos.getByRole('link', { name: /^Número do processo/ }).click();
  await page.waitForTimeout(800);
  await expect(page).toHaveURL(/aba=monitorados&tipo=processo$/);
  await expect(procurar).toHaveValue('');
  await expect(lista.getByText('0000001-00.2026.8.13.0001', { exact: true })).toBeVisible();
  await page.waitForTimeout(800);
  await expect(page).toHaveURL(/aba=monitorados&tipo=processo$/);
  expect(pedidos.slice(antes).some(q => q.has('q'))).toBe(false);
});

async function rotaMonitoramento(page, { items = [], logs = [], buscar } = {}) {
  const calls = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const req = route.request(), url = req.url(), path = new URL(url).pathname;
    if (path.endsWith('/buscar')) {
      calls.push(req.postDataJSON());
      return route.fulfill({ json: { success: true, data: buscar ?? [{ status: 'ok', encontradas: 0, vinculadas: 0 }] } });
    }
    const data = path.endsWith('/logs')
      ? { items: logs, total: logs.length, page: 1, per_page: 30, retencao_dias: 90 }
      : paginaMonitor(items, url);
    await route.fulfill({ json: { success: true, data } });
  });
  return calls;
}

test('DJEN: ajuda (?) dos botões de busca abre por teclado e é lida pelo leitor de tela', async ({ page }) => {
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  await rotaMonitoramento(page);
  const casos = [
    ['tipo=oab', 'Buscar agora', 'Consulta a OAB digitada'],
    ['aba=monitorados&tipo=oab', 'Buscar itens ativos', 'OABs são consultadas em todos os tribunais'],
    ['tipo=parte', 'Buscar agora', 'Consulta o nome digitado'],
    ['aba=monitorados&tipo=parte', 'Buscar itens ativos', 'Cada nome usa os tribunais cadastrados nele'],
    ['tipo=processo', 'Buscar agora', 'traz todo o histórico do processo no DJEN'],
    ['aba=monitorados&tipo=processo', 'Buscar itens ativos', 'todo o histórico disponível dos processos ativos'],
  ];
  for (const [busca, acao, trecho] of casos) {
    await page.goto(`/djen/monitoramento?${busca}`);
    const ajuda = page.getByRole('button', { name: `Ajuda: ${acao}`, exact: true });
    await expect(ajuda).toHaveAccessibleDescription(new RegExp(trecho));
    await ajuda.focus();
    await expect(page.getByRole('tooltip')).toContainText(trecho);
    await page.keyboard.press('Escape');
    await expect(page.getByRole('tooltip')).toHaveCount(0);
  }
});

test('DJEN: processo busca sem tribunal, com modo histórico ou período', async ({ page }) => {
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const calls = await rotaMonitoramento(page, { buscar: [{ status: 'erro', encontradas: 0, vinculadas: 0 }] });
  await page.goto('/djen/monitoramento?tipo=processo');
  await expect(page.getByRole('combobox', { name: 'Tribunais', exact: true })).toHaveCount(0);
  await expect(page.getByLabel('De', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Buscar todas as publicações' })).toHaveCount(0);
  await page.getByPlaceholder('0000000-00.0000.0.00.0000').fill('1000001-11.2026.8.13.0001');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await expect.poll(() => calls.length).toBe(1);
  expect(calls[0]).toEqual({ tipo: 'processo', valor: '1000001-11.2026.8.13.0001', unidade_id: 1, historico_completo: true });
  await page.getByRole('combobox', { name: 'Modo da busca' }).click();
  await page.getByRole('option', { name: 'Só um período', exact: true }).click();
  await expect(page.getByRole('combobox', { name: 'Tribunais', exact: true })).toHaveCount(0);
  await page.getByLabel('De', { exact: true }).fill('2026-12-01');
  await page.getByLabel('Até', { exact: true }).fill('2026-12-14');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await expect.poll(() => calls.length).toBe(2);
  expect(calls[1]).toMatchObject({ tipo: 'processo', tribunais: [], de: '2026-12-01', ate: '2026-12-14' });
  expect(calls[1].historico_completo).toBeUndefined();
});

test('DJEN: ajuda geral separa busca manual de cadastro e rotina', async ({ page }) => {
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  await rotaMonitoramento(page);
  await page.goto('/djen/monitoramento');
  await page.getByRole('button', { name: 'Ajuda sobre busca e monitoramento' }).click();
  const dialogo = page.getByRole('dialog');
  await expect(dialogo).toContainText('Sem tribunal marcado, a busca abrange todos.');
  await expect(dialogo).toContainText('para monitorar, selecionar ao menos um tribunal é obrigatório');
  await expect(dialogo).toContainText('o monitoramento não guarda tribunal; a rotina consulta todos os tribunais');
  await expect(dialogo).not.toContainText('não usam filtro de tribunal');
});

test('DJEN: teto de 10 mil resultados aparece na tela', async ({ page }) => {
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  await rotaMonitoramento(page, { buscar: [{ status: 'parcial', encontradas: 10000, vinculadas: 0, teto_atingido: true }] });
  await page.goto('/djen/monitoramento?tipo=oab');
  await page.getByPlaceholder('123456/MG').fill('123456/MG');
  await page.getByLabel('De', { exact: true }).fill('2026-12-01');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'no máximo 10 mil resultados' })).toBeVisible();
});

test('DJEN: busca com importação inclui variação e busca ao lado do campo', async ({ page }) => {
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  await page.goto('/djen/busca-parte');
  await expect(page.getByRole('button', { name: 'Adicionar', exact: true })).toHaveCount(0);
  await page.getByLabel('Nome da parte', { exact: true }).fill('Maria de Teste');
  await page.getByRole('button', { name: 'Incluir variação', exact: true }).click();
  await expect(page.getByText('Maria de Teste', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Buscar no DJEN', exact: true })).toBeEnabled();
});

test('DJEN: logs mostram o horário de Brasília', async ({ page }) => {
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  await rotaMonitoramento(page, { logs: [{ id: 1, origem: 'oab', modo: 'manual', status: 'ok',
    inicio: '2026-12-02T02:00:00', fim: '2026-12-02T02:01:00', duracao_segundos: 60, unidade_id: 1,
    execucao_id: null, parametros: {}, encontradas: 0, novas: 0, mensagem: null }] });
  await page.goto('/djen/monitoramento?aba=logs');
  await expect(page.getByText(/^01\/12\/2026,? 23:00 · oab/)).toBeVisible();
});

for (const tipo of ['oab', 'parte', 'processo']) {
  test(`DJEN: buscar todos os ${tipo} ativos continua após falha`, async ({ page }) => {
    await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
    const items = [1,2,3].map(id=>({id,tipo,valor:`Item ${id}`,tribunais:[],ativo:id!==3,unidade_id:id===2?2:1,ultimo_sucesso:null,automatico:false}));
    items.push({...items[0],id:4,tipo:tipo==='oab'?'parte':'oab',valor:'Outro tipo'});
    const calls=[];
    await page.route('**/api/djen/monitoramentos**', async route=>{
      const req=route.request(), path=new URL(req.url()).pathname;
      if(path.endsWith('/buscar')){
        calls.push(req.postDataJSON());
        if(calls.length===1) return route.fulfill({status:503,json:{success:false,error:{message:'Falha simulada'}}});
        return route.fulfill({json:{success:true,data:[{status:'ok',encontradas:2,vinculadas:1}]}});
      }
      await route.fulfill({json:{success:true,data:path.endsWith('/logs')?{items:[],total:0,page:1,per_page:30,retencao_dias:90}:paginaMonitor(items,req.url())}});
    });
    await page.goto(`/djen/monitoramento?aba=monitorados&tipo=${tipo}`);
    await page.getByRole('button',{name:'Buscar itens ativos',exact:true}).click();
    await expect.poll(()=>calls.length).toBe(2);
    expect(calls.map(c=>c.valor)).toEqual(['Item 1','Item 2']);
    expect(calls.map(c=>c.unidade_id)).toEqual([1,2]);
    for(const c of calls){
      expect(c.tipo).toBe(tipo);
      if (tipo === 'processo') {
        // Processos: histórico disponível, sem período nem tribunal.
        expect(c.historico_completo).toBe(true);
        expect(c.de).toBeUndefined();
        expect(c.tribunais).toBeUndefined();
        continue;
      }
      expect(c.de).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      expect(c.ate).toMatch(/^\d{4}-\d{2}-\d{2}$/);
      expect(c.tribunais).toEqual([]);
      expect(c.historico_completo).toBeUndefined();
    }
    await expect(page.getByText(/1 item\(ns\) com falha/)).toBeVisible();
    await expect(page.getByRole('button',{name:'Buscar itens ativos',exact:true})).toBeEnabled();
  });
}

test('DJEN: CNJ vinculado é link e histórico completo ignora filtros',async({page})=>{
  const state = await acervoSetup(page);
  state.items.forEach(i => i.numero_processo = '00000010020268130001');
  const calls=[];
  const item={id:1,tipo:'processo',valor:'00000010020268130001',processo_id:77,tribunais:[],ativo:true,automatico:true,unidade_id:1,ultimo_sucesso:null};
  await page.route('**/api/djen/monitoramentos**',async route=>{
    const req=route.request(),path=new URL(req.url()).pathname;
    let data;
    if(path.endsWith('/buscar')){calls.push(req.postDataJSON());data=[{status:'ok',encontradas:3,vinculadas:3}];}
    else data=path.endsWith('/logs')?{items:[],total:0,page:1,per_page:30,retencao_dias:90}:paginaMonitor([item],req.url());
    await route.fulfill({json:{success:true,data}});
  });
  await page.goto('/djen/monitoramento?aba=monitorados&tipo=processo');
  await expect(page.getByRole('link',{name:'0000001-00.2026.8.13.0001',exact:true})).toHaveAttribute('href','/processos/77');
  await page.locator('section').getByRole('link',{name:'Buscar agora',exact:true}).click();
  await expect(page).toHaveURL(`/djen/monitoramento?tipo=processo&valor=${item.valor}`);
  await expect(page.getByPlaceholder('0000000-00.0000.0.00.0000')).toHaveValue('0000001-00.2026.8.13.0001');
  await page.getByRole('button',{name:'Buscar agora',exact:true}).click();
  await expect.poll(()=>calls.length).toBe(1);
  expect(calls[0]).toEqual({tipo:'processo',valor:'0000001-00.2026.8.13.0001',unidade_id:1,historico_completo:true});
  await expect(page.getByText('3 publicações encontradas, 0 novas no acervo, 3 já estavam lá, 3 vinculadas a processo nesta busca.')).toBeVisible();
  await page.getByRole('link',{name:'Ver no acervo',exact:true}).click();
  await expect(page).toHaveURL(`/djen?numero_processo=${item.valor}`);
  await expect(page.getByLabel('Número do processo', {exact:true})).toHaveValue(item.valor);
  await expect(page.getByRole('button',{name:'Revisar',exact:true})).toHaveCount(2);
  expect(state.errors).toEqual([]);
});

test('DJEN: detalhes do processo busca histórico com progresso',async({page})=>{
  await setup(page,{user:{...user,tenant:{sigla:'ENS',djen_ativo:true}}});
  const processo={id:91,especie:'Ação',numero:'00000010020268130001',numero_cnj:'00000010020268130001',id_caso:null,unidade_id:1,status:true,id_criado_por:1,partes:[],etiquetas:[],total_publicacoes:0};
  await page.route('**/api/processos/91',r=>r.fulfill({json:{success:true,data:processo}}));
  let concluir;
  const aguardar=new Promise(resolve=>{concluir=resolve;});
  let chamadas=0;
  await page.route('**/api/processos/91/djen/buscar',async r=>{
    chamadas++;await aguardar;
    await r.fulfill({json:{success:true,data:{novas:3,atualizadas:0,vinculadas:3,djen_consultado_em:'2026-11-17T12:00:00'}}});
  });
  await page.goto('/processos/91');
  await page.getByRole('button',{name:'Buscar todas as publicações',exact:true}).click();
  await expect(page.getByRole('progressbar')).toBeVisible();
  concluir();
  await expect(page.getByText('3 publicação(ões) nova(s) no DJEN.',{exact:true})).toBeVisible();
  await expect(page.getByRole('progressbar')).toHaveCount(0);
  expect(chamadas).toBe(1);
});

test('DJEN: detalhes do acervo usam o ID operacional correto e preservam filtros',async({page})=>{
  const state=await acervoSetup(page);
  Object.assign(state.items[0],{rotulo:'relevante',situacao:'vinculada',comunicacao_id:5,id_processo:77,id_caso:31});
  await page.route('**/api/djen/publicacoes/5',r=>r.fulfill({json:{success:true,data:{
    ...state.items[0],id:5,ativo:true,tipo_comunicacao:'Intimação',
    destinatarios:[],advogados:[],texto_html_seguro:'<p>Texto operacional seguro.</p>',pode_vincular:false
  }}}));
  await page.goto('/djen?rotulo=relevante');
  await page.getByRole('button',{name:'Revisar',exact:true}).click();
  await page.getByRole('link',{name:'Ler publicação e histórico',exact:true}).click();
  await expect(page).toHaveURL(/\/djen\/acervo\/1\?/);
  await expect(page.getByRole('link',{name:'Abrir operação',exact:true})).toHaveAttribute('href','/djen/publicacoes/5');
  await expect(page.getByRole('link',{name:'Abrir processo',exact:true})).toHaveAttribute('href','/processos/77');
  await expect(page.getByRole('link',{name:'Abrir caso',exact:true})).toHaveAttribute('href','/casos/31');
  await expect(page.getByText('Destinatários',{exact:true})).toBeVisible();
  await expect(page.getByText('Advogados',{exact:true})).toBeVisible();
  await page.getByRole('link',{name:'Voltar',exact:true}).click();
  await expect(page).toHaveURL(/\/djen\?rotulo=relevante$/);
  await page.getByRole('button',{name:'Revisar',exact:true}).click();
  await page.getByRole('link',{name:'Ler publicação e histórico',exact:true}).click();
  await page.getByRole('link',{name:'Abrir operação',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Intimação',exact:true})).toBeVisible();
  await expect(page.getByRole('region',{name:'Texto da publicação'})).toHaveText('Texto operacional seguro.');
  expect(state.errors).toEqual([]);
});

for (const [nome, resultado, aviso] of [
  ['falha total', [{ status: 'erro', encontradas: 0, vinculadas: 0 }], 'Não foi possível consultar o DJEN'],
  ['falha depois de receber parte', [{ status: 'erro', encontradas: 3, vinculadas: 0 }], 'Busca incompleta. 3 resultados'],
])
  test(`DJEN: aviso da busca manual com ${nome}`, async ({ page }) => {
    await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
    await page.route('**/api/djen/monitoramentos**', async route => {
      const url = new URL(route.request().url());
      const data = url.pathname.endsWith('/logs')
        ? { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } : paginaMonitor([], url.href);
      await route.fulfill({ json: { success: true, data } });
    });
    await page.route('**/api/djen/monitoramentos/buscar', route =>
      route.fulfill({ json: { success: true, data: resultado } }));
    await page.goto('/djen/monitoramento?tipo=processo');
    await page.getByPlaceholder('0000000-00.0000.0.00.0000').fill('1000001-11.2026.8.13.0001');
    await page.getByRole('button', { name: 'Buscar agora', exact: true }).first().click();
    await expect(page.locator('[data-sonner-toast]')).toContainText([aviso]);
  });
test('DJEN: monitorar nome depois da busca exige tribunal e permite corrigir', async ({ page }) => {
  const { errors } = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const actions = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (path.endsWith('/buscar'))
      return route.fulfill({ json: { success: true, data: [{ status: 'ok', encontradas: 0, novas: 0, vinculadas: 0 }] } });
    if (req.method() === 'POST') actions.push(req.postDataJSON());
    const data = path.endsWith('/logs')
      ? { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } : paginaMonitor([], req.url());
    await route.fulfill({ json: { success: true, data } });
  });
  await page.goto('/djen/monitoramento');
  await page.getByLabel('Nome da parte', { exact: true }).fill('Pessoa de Teste');
  await page.getByLabel('De', { exact: true }).fill('2026-12-01');
  await page.getByLabel('Até', { exact: true }).fill('2026-12-14');
  await page.getByRole('combobox', { name: 'Tribunais', exact: true }).click();
  await page.getByRole('option', { name: 'TJMG', exact: true }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await expect(page.getByText('Nenhuma publicação em TJMG no período. Tente com todos os tribunais.')).toBeVisible();
  await page.getByRole('button', { name: 'Adicionar ao monitoramento', exact: true }).click();
  const dialogo = page.getByRole('dialog');
  // Veio TJMG da busca; sem tribunal, não monitora.
  await dialogo.getByRole('button', { name: 'Limpar tribunais', exact: true }).click();
  await dialogo.getByRole('button', { name: 'Monitorar', exact: true }).click();
  const tribunais = dialogo.getByRole('combobox', { name: 'Tribunais', exact: true });
  await expect(tribunais).toHaveAttribute('aria-invalid', 'true');
  await expect(dialogo.getByRole('alert').filter({ hasText: 'Para monitorar por nome' })).toBeVisible();
  expect(actions).toEqual([]);
  await tribunais.click();
  await page.getByRole('option', { name: 'TRF6', exact: true }).click();
  await page.keyboard.press('Escape');
  await expect(tribunais).not.toHaveAttribute('aria-invalid', 'true');
  await dialogo.getByRole('button', { name: 'Monitorar', exact: true }).click();
  await expect.poll(() => actions.length).toBe(1);
  expect(actions[0]).toEqual({ tipo: 'parte', valor: 'Pessoa de Teste', tribunais: ['TRF6'], unidade_id: 1 });
  await expect(page.getByRole('link', { name: 'Adicionado ao monitoramento · ver em Monitorados', exact: true }))
    .toHaveAttribute('href', /^\/djen\/monitoramento\?(?=.*aba=monitorados)(?=.*tipo=parte)/);
  expect(errors).toEqual([]);
});

// Como a API: `valor` normalizado (aqui, espaços e caixa) e só a unidade do header.
function rotaMonitores(page, items, opcoes = {}) {
  const r = { consultas: [], posts: [] };
  return page.route('**/api/djen/monitoramentos**', async route => {
    const req = route.request(), url = new URL(req.url()), path = url.pathname;
    const unidade = req.headers()['x-unidade-id'];
    if (path.endsWith('/logs'))
      return route.fulfill({ json: { success: true, data: { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } } });
    if (path.endsWith('/buscar')) {
      await opcoes.antesDaBusca?.();
      return route.fulfill({ json: { success: true, data: [{ status: 'ok', encontradas: 0, novas: 0, vinculadas: 0 }] } });
    }
    if (req.method() === 'POST') {
      r.posts.push(req.postDataJSON());
      return opcoes.post ? opcoes.post(route) : route.fulfill({ status: 201, json: { success: true, data: null } });
    }
    const valor = url.searchParams.get('valor');
    const daUnidade = items.filter(i => String(i.unidade_id) === unidade);
    if (valor === null) return route.fulfill({ json: { success: true, data: paginaMonitor(daUnidade, req.url()) } });
    r.consultas.push({ valor, unidade });
    if (opcoes.consulta) return opcoes.consulta(route);
    const chave = valor.trim().split(/\s+/).join(' ').toUpperCase();
    await route.fulfill({ json: { success: true, data: paginaMonitor(daUnidade.filter(i => i.valor === chave), req.url()) } });
  }).then(() => r);
}

test('DJEN: busca reconhece pela API o já monitorado, na unidade da busca, mesmo trocando a ativa', async ({ page }) => {
  const duas = [...unidades, { id: 2, nome: 'Nova Lima', sigla: 'NL', ativa: true }];
  const { errors } = await setup(page, { user: { ...user, unidades: duas, tenant: { sigla: 'ENS', djen_ativo: true } } });
  // Pausado na unidade 1 conta; o mesmo nome só na unidade 2 não.
  const base = { tipo: 'parte', tribunais: ['TJMG'], automatico: false, ultimo_sucesso: null };
  const items = [
    { ...base, id: 7, valor: 'PESSOA DE TESTE', ativo: false, unidade_id: 1 },
    { ...base, id: 8, valor: 'OUTRA PESSOA', ativo: true, unidade_id: 2 }
  ];
  let liberar = null;
  const r = await rotaMonitores(page, items, { antesDaBusca: () => liberar?.promise });
  await page.goto('/djen/monitoramento');
  const nome = page.getByLabel('Nome da parte', { exact: true });
  await nome.fill('  pessoa   de teste ');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  const ja = page.getByRole('link', { name: 'Já monitorado · ver em Monitorados', exact: true });
  await expect(ja).toHaveAttribute('href', /^\/djen\/monitoramento\?(?=.*aba=monitorados)(?=.*tipo=parte)/);
  await expect(page.getByRole('button', { name: 'Adicionar ao monitoramento', exact: true })).toHaveCount(0);
  expect(r.consultas).toEqual([{ valor: 'pessoa   de teste', unidade: '1' }]);

  // Troca a unidade ativa no meio da busca: a conferência continua na unidade da busca.
  liberar = Promise.withResolvers();
  await nome.fill('Outra Pessoa');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await page.getByLabel('Unidade ativa').first().click();
  await page.getByRole('option', { name: 'Nova Lima' }).click();
  liberar.resolve();
  await expect(page.getByRole('button', { name: 'Adicionar ao monitoramento', exact: true })).toBeVisible();
  expect(r.consultas.at(-1)).toEqual({ valor: 'Outra Pessoa', unidade: '1' });
  expect(r.posts).toEqual([]);
  expect(errors).toEqual([]);
});

test('DJEN: falha ao conferir não afirma ausência; navegar antes da resposta não quebra a tela', async ({ page }) => {
  const { errors } = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const items = [{ id: 7, tipo: 'parte', valor: 'PESSOA DE TESTE', tribunais: ['TJMG'], ativo: true, automatico: false, unidade_id: 1, ultimo_sucesso: null }];
  let consulta = route => route.fulfill({ status: 500, json: { success: false, error: { message: 'Falha' } } });
  await rotaMonitores(page, items, { consulta: route => consulta(route) });
  await page.goto('/djen/monitoramento');
  await page.getByLabel('Nome da parte', { exact: true }).fill('Pessoa de Teste');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await expect(page.getByText('Não foi possível conferir se já é monitorado.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Adicionar ao monitoramento', exact: true })).toBeVisible();

  // A resposta (positiva) chega depois de trocar de tipo: não vale para a tela nova.
  const segura = Promise.withResolvers();
  let pedida = false;
  consulta = async route => {
    pedida = true;
    await segura.promise;
    await route.fulfill({ json: { success: true, data: paginaMonitor(items, route.request().url()) } });
  };
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await expect.poll(() => pedida).toBe(true);
  await page.getByRole('navigation', { name: 'Buscar por' }).getByRole('link', { name: 'OAB', exact: true }).click();
  await expect(page).toHaveURL(/tipo=oab/);
  segura.resolve();
  await page.waitForTimeout(300);
  await expect(page.getByRole('link', { name: /Já monitorado/ })).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('DJEN: incluir item que já existe com outra grafia é recusado e não altera o monitor', async ({ page }) => {
  const { errors } = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  // Grafia acentuada pausada em TJMG; a busca sem acento não a reconhece (a API compara pela colação do banco).
  const items = [{ id: 16, tipo: 'parte', valor: 'LÍDIA SINTÉTICA', tribunais: ['TJMG'], ativo: false, automatico: false, unidade_id: 1, ultimo_sucesso: null }];
  const r = await rotaMonitores(page, items, {
    post: route => route.fulfill({ status: 409, json: { success: false, error: { code: 'CONFLICT', message: 'Já monitorado nesta unidade', details: { id: 16 } } } })
  });
  await page.goto('/djen/monitoramento');
  await page.getByLabel('Nome da parte', { exact: true }).fill('Lidia Sintetica');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await page.getByRole('button', { name: 'Adicionar ao monitoramento', exact: true }).click();
  const dialogo = page.getByRole('dialog');
  await dialogo.getByRole('combobox', { name: 'Tribunais', exact: true }).click();
  await page.getByRole('option', { name: 'TRF6', exact: true }).click();
  await page.keyboard.press('Escape');
  await dialogo.getByRole('button', { name: 'Monitorar', exact: true }).click();
  await expect(page.getByRole('link', { name: 'Já monitorado · ver em Monitorados', exact: true })).toBeVisible();
  await expect(page.getByText('Adicionado ao monitoramento', { exact: false })).toHaveCount(0);
  await expect(dialogo).toHaveCount(0);
  expect(r.posts).toEqual([{ tipo: 'parte', valor: 'Lidia Sintetica', tribunais: ['TRF6'], unidade_id: 1 }]);

  // Em Monitorados, o erro fica no campo e o texto digitado permanece.
  await page.getByRole('link', { name: 'Já monitorado · ver em Monitorados', exact: true }).click();
  await expect(page.getByText('Pausado: fica fora da varredura automática')).toBeVisible();
  await expect(page.getByText(/· TJMG$/)).toBeVisible();
  const form = page.getByRole('form', { name: 'Adicionar ao monitoramento' });
  const campo = form.getByLabel('Nome', { exact: true });
  await campo.fill('lidia sintetica');
  await form.getByRole('combobox', { name: 'Tribunais', exact: true }).click();
  await page.getByRole('option', { name: 'TJMG', exact: true }).click();
  await page.keyboard.press('Escape');
  await campo.press('Enter');
  await expect(form.getByRole('alert').filter({ hasText: 'Já monitorado nesta unidade' })).toBeVisible();
  await expect(campo).toHaveAttribute('aria-invalid', 'true');
  await expect(campo).toHaveAttribute('aria-describedby', 'novo-valor-erro');
  await expect(campo).toHaveValue('lidia sintetica');
  expect(r.posts).toHaveLength(2);
  expect(errors).toEqual([]);
});

for (const status of [201, 400]) test(`DJEN: inclusão em Monitorados (${status}) não limpa nem marca erro no formulário de outra unidade`, async ({ page }) => {
  const duas = [...unidades, { id: 2, nome: 'Nova Lima', sigla: 'NL', ativa: true }];
  const { errors } = await setup(page, { user: { ...user, unidades: duas, tenant: { sigla: 'ENS', djen_ativo: true } } });
  {
    const segura = Promise.withResolvers();
    const r = await rotaMonitores(page, [], {
      post: async route => {
        await segura.promise;
        await route.fulfill(status === 201 ? { status, json: { success: true, data: null } }
          : { status, json: { success: false, error: { message: 'Informe a OAB no formato 123456/MG' } } });
      }
    });
    await page.goto('/djen/monitoramento?aba=monitorados&tipo=oab');
    await page.getByLabel('Unidade ativa').first().click();
    await page.getByRole('option', { name: 'Belo Horizonte' }).click();
    const form = page.getByRole('form', { name: 'Adicionar ao monitoramento' });
    const campo = form.getByLabel('OAB (número/UF)', { exact: true });
    await campo.fill('333333/MG');
    await campo.press('Enter');
    await expect(form).toHaveAttribute('aria-busy', 'true');
    // Mesmo texto, outra unidade: o envio de BH não pode limpar nem acusar erro aqui.
    await page.getByLabel('Unidade ativa').first().click();
    await page.getByRole('option', { name: 'Nova Lima' }).click();
    segura.resolve();
    await expect(form).not.toHaveAttribute('aria-busy', 'true');
    await expect(campo).toHaveValue('333333/MG');
    await expect(campo).not.toHaveAttribute('aria-invalid', 'true');
    expect(r.posts).toEqual([{ tipo: 'oab', valor: '333333/MG', tribunais: [], unidade_id: 1 }]);
  }
  expect(errors).toEqual([]);
});

test('DJEN: inclusão em Monitorados não apaga o que foi digitado durante o envio', async ({ page }) => {
  const { errors } = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const segura = Promise.withResolvers();
  const r = await rotaMonitores(page, [], {
    post: async route => { await segura.promise; await route.fulfill({ status: 201, json: { success: true, data: null } }); }
  });
  await page.goto('/djen/monitoramento?aba=monitorados&tipo=oab');
  const form = page.getByRole('form', { name: 'Adicionar ao monitoramento' });
  const campo = form.getByLabel('OAB (número/UF)', { exact: true });
  await campo.fill('111111/MG');
  await campo.press('Enter');
  await expect(form).toHaveAttribute('aria-busy', 'true');
  await expect(form.getByRole('button', { name: 'Adicionando…', exact: true })).toBeDisabled();
  await campo.fill('222222/MG');
  segura.resolve();
  await expect(form.getByRole('button', { name: 'Adicionar ao monitoramento', exact: true })).toBeVisible();
  await expect(campo).toHaveValue('222222/MG');
  expect(r.posts).toEqual([{ tipo: 'oab', valor: '111111/MG', tribunais: [], unidade_id: 1 }]);
  expect(errors).toEqual([]);
});

test('DJEN: Monitorados inclui nome avulso na unidade ativa e recusa sem tribunal', async ({ page }) => {
  const { errors } = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const actions = [];
  let items = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (req.method() === 'POST') {
      const corpo = req.postDataJSON();
      actions.push(corpo);
      items = [{ id: 1, ...corpo, valor: corpo.valor.toUpperCase(), ativo: true, automatico: false, ultimo_sucesso: null }];
    }
    const data = path.endsWith('/logs')
      ? { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } : paginaMonitor(items, req.url());
    await route.fulfill({ json: { success: true, data } });
  });
  await page.goto('/djen/monitoramento?tipo=parte&aba=monitorados');
  const form = page.getByRole('form', { name: 'Adicionar ao monitoramento' });
  await form.getByLabel('Nome', { exact: true }).fill('Fulano Avulso');
  await form.getByRole('button', { name: 'Adicionar ao monitoramento', exact: true }).click();
  const tribunais = form.getByRole('combobox', { name: 'Tribunais', exact: true });
  await expect(tribunais).toHaveAttribute('aria-invalid', 'true');
  await expect(form.getByRole('alert').filter({ hasText: 'Para monitorar por nome' })).toBeVisible();
  expect(actions).toEqual([]);
  await tribunais.click();
  await page.getByRole('option', { name: 'TJMG', exact: true }).click();
  await page.keyboard.press('Escape');
  await form.getByRole('button', { name: 'Adicionar ao monitoramento', exact: true }).click();
  await expect.poll(() => actions.length).toBe(1);
  // Sem parte: só tipo, valor, tribunais e a unidade ativa.
  expect(actions[0]).toEqual({ tipo: 'parte', valor: 'Fulano Avulso', tribunais: ['TJMG'], unidade_id: 1 });
  await expect(page.getByText('FULANO AVULSO', { exact: true })).toBeVisible();
  await expect(form.getByLabel('Nome', { exact: true })).toHaveValue('');
  expect(errors).toEqual([]);
});

test('DJEN: repetir período usa o pedido original e diz que é só a repetição', async ({ page }) => {
  const { errors } = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const buscas = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (path.endsWith('/buscar')) {
      const corpo = req.postDataJSON();
      buscas.push(corpo);
      // A primeira janela falha só na primeira vez.
      const falha = corpo.de === '2026-11-01' && buscas.filter(b => b.de === '2026-11-01').length === 1;
      return route.fulfill({ json: { success: true, data: [falha
        ? { status: 'erro', encontradas: 0, novas: 0, vinculadas: 0 }
        : { status: 'ok', encontradas: 2, novas: 1, vinculadas: 0 }] } });
    }
    const data = path.endsWith('/logs')
      ? { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } : paginaMonitor([], req.url());
    await route.fulfill({ json: { success: true, data } });
  });
  await page.goto('/djen/monitoramento');
  await page.getByLabel('Nome da parte', { exact: true }).fill('Pessoa de Teste');
  await page.getByLabel('De', { exact: true }).fill('2026-11-01');
  await page.getByLabel('Até', { exact: true }).fill('2026-12-14');
  const tribunais = page.getByRole('combobox', { name: 'Tribunais', exact: true });
  await tribunais.click();
  await page.getByRole('option', { name: 'TJMG', exact: true }).click();
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await expect(page.getByText(/^2 publicações encontradas, 1 nova no acervo, 1 já estava lá, nenhum vínculo novo com processo nesta busca\. Resultado incompleto: parte da consulta falhou\.$/)).toBeVisible();
  await expect(page.getByRole('link', { name: 'Ver no acervo', exact: true }))
    .toHaveAttribute('href', '/djen?nome_parte=Pessoa+de+Teste&tribunal=TJMG&inicio=2026-11-01&fim=2026-12-14');
  // Trocar o filtro depois não muda o que é repetido.
  await page.getByRole('button', { name: 'Limpar tribunais', exact: true }).click();
  await page.getByRole('button', { name: 'Repetir só este período', exact: true }).click();
  await expect(page.getByText('Repetição dos períodos com falha: 2 publicações encontradas, 1 nova no acervo, 1 já estava lá, nenhum vínculo novo com processo nesta busca.')).toBeVisible();
  await expect(page.getByText('A contagem acima é só da repetição; o restante do período foi consultado antes.')).toBeVisible();
  expect(buscas).toHaveLength(3);
  expect(buscas[2]).toEqual({ tipo: 'parte', valor: 'Pessoa de Teste', tribunais: ['TJMG'], unidade_id: 1, de: '2026-11-01', ate: '2026-11-30' });
  expect(errors).toEqual([]);
});

test('DJEN: falha não vira ausência, e histórico incompleto fica avisado na tela', async ({ page }) => {
  await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  let resposta = { status: 'erro', encontradas: 0, novas: 0, vinculadas: 0 };
  const calls = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (path.endsWith('/buscar')) { calls.push(req.postDataJSON()); return route.fulfill({ json: { success: true, data: [resposta] } }); }
    const data = path.endsWith('/logs')
      ? { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } : paginaMonitor([], req.url());
    await route.fulfill({ json: { success: true, data } });
  });
  await page.goto('/djen/monitoramento');
  await page.getByLabel('Nome da parte', { exact: true }).fill('Pessoa de Teste');
  await page.getByLabel('De', { exact: true }).fill('2026-12-01');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await expect(page.getByText('A consulta não foi concluída: não dá para afirmar que não há publicações. Repita a busca.')).toBeVisible();
  await expect(page.getByText(/Tente com todos os tribunais/)).toHaveCount(0);

  resposta = { status: 'erro', encontradas: 20, novas: 20, vinculadas: 0 };
  await page.getByRole('navigation', { name: 'Buscar por' }).getByRole('link', { name: 'Número do processo', exact: true }).click();
  await page.getByPlaceholder('0000000-00.0000.0.00.0000').fill('1000001-11.2026.8.13.0001');
  await page.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await expect(page.getByText('O histórico veio incompleto: parte das publicações pode ter ficado de fora.')).toBeVisible();
  resposta = { status: 'ok', encontradas: 22, novas: 2, vinculadas: 0 };
  await page.getByRole('button', { name: 'Repetir a busca do histórico', exact: true }).click();
  await expect.poll(() => calls.length).toBe(3);
  expect(calls[2]).toEqual({ tipo: 'processo', valor: '1000001-11.2026.8.13.0001', unidade_id: 1, historico_completo: true });
  await expect(page.getByText('O histórico veio incompleto: parte das publicações pode ter ficado de fora.')).toHaveCount(0);
  await expect(page.getByText(/^Repetição do histórico completo: 22 publicações encontradas/)).toBeVisible();
  await expect(page.getByText(/o restante do período foi consultado antes/)).toHaveCount(0);
});

test('DJEN: troca de unidade durante a busca não apaga o resultado nem muda o acervo', async ({ page }) => {
  const duas = [...unidades, { id: 2, nome: 'Nova Lima', sigla: 'NL', ativa: true }];
  const { errors } = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true }, unidades: duas } });
  const buscas = [];
  let soltarBusca, soltarRefresh;
  const busca = new Promise(r => (soltarBusca = r)), refresh = new Promise(r => (soltarRefresh = r));
  await page.route('**/api/djen/monitoramentos**', async route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (path.endsWith('/buscar')) {
      const corpo = req.postDataJSON();
      buscas.push(corpo);
      if (buscas.length === 1) await busca;
      return route.fulfill({ json: { success: true, data: [{ status: 'ok', encontradas: 1, novas: 1, vinculadas: 0 }] } });
    }
    // O refresh da troca para Nova Lima termina depois da busca.
    if (req.headers()['x-unidade-id'] === '2') await refresh;
    const data = path.endsWith('/logs')
      ? { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } : paginaMonitor([], req.url());
    await route.fulfill({ json: { success: true, data } });
  });
  await page.goto('/djen/monitoramento');
  const form = page.locator('form').filter({ has: page.getByLabel('Nome da parte', { exact: true }) });
  await form.getByLabel('Nome da parte', { exact: true }).fill('Pessoa de Teste');
  await form.getByLabel('De', { exact: true }).fill('2026-11-01');
  await form.getByLabel('Até', { exact: true }).fill('2026-12-14');
  await form.getByRole('button', { name: 'Buscar agora', exact: true }).click();
  await expect.poll(() => buscas.length).toBe(1);
  await form.getByLabel('Unidade ativa').click();
  await page.getByRole('option', { name: 'Nova Lima' }).click();
  soltarBusca();
  const resultado = page.getByText(/^2 publicações encontradas, 2 novas no acervo/);
  await expect(resultado).toBeVisible();
  soltarRefresh();
  await page.waitForLoadState('networkidle');
  await expect(resultado).toBeVisible();
  expect(buscas.map(b => b.unidade_id)).toEqual([1, 1]);
  const acervo = [];
  page.on('request', req => {
    if (/\/api\/djen\/acervo\?/.test(req.url())) acervo.push(req.headers()['x-unidade-id']);
  });
  await page.getByRole('link', { name: 'Ver no acervo', exact: true }).hover();
  await page.waitForTimeout(300); // tempo para o preload por hover disparar, se existir
  await page.getByRole('link', { name: 'Ver no acervo', exact: true }).click();
  await expect(page).toHaveURL(/\/djen\?nome_parte=Pessoa\+de\+Teste/);
  expect(await page.evaluate(() => localStorage.getItem('unidade_ativa'))).toBe('1');
  await expect.poll(() => acervo.length).toBeGreaterThan(0);
  expect(acervo).not.toContain('2');
  expect(errors.filter(e => !/acervo/i.test(e))).toEqual([]);
});

test('DJEN: card mostra partes, confirma sugestão e lote permite sem parte', async ({ page }) => {
  const state = await acervoSetup(page);
  state.items[0].partes = ['Fulana Fictícia', 'Empresa Fictícia'];
  state.items[0].atendidos_sugeridos = [{id:42,nome:'Fulana Fictícia'}];
  state.items[1].atendidos_sugeridos = [{id:43,nome:'Homônimo'}, {id:44,nome:'Homônimo'}];
  await page.goto('/djen');
  await expect(page.getByText('Fulana Fictícia · Empresa Fictícia')).toBeVisible();
  await page.getByRole('button',{name:'Revisar',exact:true}).first().click();
  await page.getByRole('button',{name:'Revisar',exact:true}).first().click();
  await expect(page.getByRole('combobox',{name:'Parte da publicação 98001'})).toContainText('Fulana Fictícia');
  await expect(page.getByRole('combobox',{name:'Parte da publicação 98002'})).toContainText('Escolha a parte');
  await expect(page.getByRole('button',{name:'Selecionar Atendidos',exact:true})).toHaveCount(0);
  await page.setViewportSize({width:768,height:1024});
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({path:'/tmp/djen-partes-cards.png',fullPage:true});
  await page.getByRole('button',{name:'Confirmar parte e importar'}).click();
  await expect(page.getByRole('link',{name:'Processo #71'})).toBeVisible();
  expect(state.actions[0].body).toMatchObject({ids:[98001],id_atendido:42,sem_parte:false});
  await page.getByRole('checkbox',{name:'Selecionar publicação 98002'}).check();
  await importarSemParte(page);
  await expect(page.getByRole('link',{name:'Processo #71'})).toHaveCount(2);
  expect(state.actions[1].body).toMatchObject({ids:[98002],sem_parte:true});
  expect(state.actions[1].body).not.toHaveProperty('id_atendido');
  expect(state.errors).toEqual([]);
});

test('DJEN: parte sugerida pelo nome monitorado, estimada e com homônimos', async ({ page }) => {
  const state = await acervoSetup(page);
  state.items[1].numero_processo = '00000000120268130001';
  // A mesma pessoa pela origem e pelos destinatários: uma opção só, a da parte.
  state.items[0].atendidos_sugeridos = [{id:42,nome:'Fulana Fictícia'}];
  state.items[0].partes_sugeridas = [{id_parte:900,id_atendido:42,nome:'Fulana Fictícia',estimada:true}];
  state.items[1].partes_sugeridas = [{id_parte:901,id_atendido:null,nome:'Município Fictício',estimada:false},
    {id_parte:902,id_atendido:null,nome:'Município Fictício',estimada:false}];
  await page.goto('/djen');
  await expect(page.getByRole('columnheader',{name:'Parte sugerida'})).toBeVisible();
  await page.getByRole('button',{name:'Revisar',exact:true}).first().click();
  await page.getByRole('button',{name:'Revisar',exact:true}).first().click();
  await expect(page.getByText('Parte sugerida pelo nome monitorado que trouxe a publicação (origem estimada). Confirme antes de importar.')).toBeVisible();
  await expect(page.getByText('Mais de uma parte tem o nome monitorado como variação. Escolha quem associar.')).toBeVisible();
  await expect(page.getByRole('combobox',{name:'Parte da publicação 98001'})).toContainText('Fulana Fictícia');
  await expect(page.getByRole('combobox',{name:'Parte da publicação 98002'})).toContainText('Escolha a parte');
  await page.getByRole('combobox',{name:'Parte da publicação 98001'}).click();
  await expect(page.getByRole('option',{name:'Fulana Fictícia (origem estimada)'})).toHaveCount(1);
  await page.keyboard.press('Escape');
  await page.getByRole('combobox',{name:'Parte da publicação 98002'}).click();
  await expect(page.getByRole('option',{name:'Município Fictício'})).toHaveCount(2);
  await page.keyboard.press('Escape');
  await page.getByRole('button',{name:'Confirmar parte e importar'}).click();
  await expect(page.getByRole('link',{name:'Processo #71'})).toBeVisible();
  expect(state.actions[0].body).toMatchObject({ids:[98001],id_parte:900,lado:'representado',sem_parte:false});
  expect(state.actions[0].body).not.toHaveProperty('id_atendido');
  expect(state.errors).toEqual([]);
});

test('DJEN: monitorados mostram a parte, vinculam, trocam e desvinculam', async ({ page }) => {
  const state = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const base = { tipo: 'parte', tribunais: ['TJMG'], ativo: true, automatico: false, ultimo_sucesso: null, unidade_id: 1 };
  const items = [{ ...base, id: 1, valor: 'BANCO FICTICIO SA', parte: { id_parte: 7, nome: 'Banco Fictício S.A.', ativo: true } },
    { ...base, id: 2, valor: 'MUNICIPIO FICTICIO', parte: null },
    { ...base, id: 3, valor: 'NOME DA INATIVA', parte: { id_parte: 8, nome: 'Parte Inativa', ativo: false } },
    { ...base, id: 4, valor: 'NOME DE OUTRA UNIDADE', parte: { id_parte: 9, nome: null, ativo: true } }];
  const gravados = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const url = route.request().url();
    if (url.includes('/logs'))
      return route.fulfill({ json: { success: true, data: { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } } });
    if (route.request().method() === 'PATCH') {
      const corpo = route.request().postDataJSON();
      const id = Number(new URL(url).pathname.split('/').pop());
      gravados.push({ id, ...corpo });
      const item = items.find(i => i.id === id);
      item.parte = corpo.id_parte === 901 ? { id_parte: 901, nome: 'Prefeitura Fictícia', ativo: true }
        : corpo.id_atendido === 55 ? { id_parte: 902, nome: 'Atendida Fictícia', ativo: true } : null;
      return route.fulfill({ json: { success: true, message: 'Monitoramento atualizado' } });
    }
    await route.fulfill({ json: { success: true, data: paginaMonitor(items, url) } });
  });
  await page.route('**/api/partes?q=**', route => route.fulfill({ json: { success: true, data: [
    { id_parte: 901, id_atendido: null, nome: 'Prefeitura Fictícia', tipo: 'orgao_publico', sem_triagem: false },
    { id_parte: null, id_atendido: 55, nome: 'Atendida Fictícia', tipo: 'fisica', sem_triagem: false }] } }));
  await page.goto('/djen/monitoramento?aba=monitorados&tipo=parte');
  await expect(page.getByLabel('Nome', { exact: true })).toBeVisible();
  const lista = page.locator('section').filter({ hasText: 'Cada item usa a própria unidade' });
  await expect(lista.getByRole('link', { name: 'Banco Fictício S.A.' })).toHaveAttribute('href', '/processos/partes/7');
  await expect(lista.getByText('sem parte', { exact: true })).toBeVisible();
  // Parte inativa e parte de atendido de outra unidade continuam vinculadas.
  await expect(lista.getByText('(parte inativa)')).toBeVisible();
  await expect(lista.getByText('parte de outra unidade', { exact: true })).toBeVisible();
  // A ação aparece em toda linha, com ou sem parte.
  await expect(lista.getByRole('button', { name: 'Vincular à parte' })).toHaveCount(4);
  await lista.getByRole('button', { name: 'Vincular à parte' }).nth(2).click();
  await expect(lista.getByText('Vinculado a')).toContainText('Parte Inativa (inativa)');
  await lista.getByRole('button', { name: 'Desvincular' }).click();
  await expect(lista.getByText('(parte inativa)')).toHaveCount(0);
  await lista.getByRole('button', { name: 'Vincular à parte' }).nth(1).click();
  await lista.getByLabel('Parte para vincular a MUNICIPIO FICTICIO').fill('Fict');
  await lista.getByRole('button', { name: /Prefeitura Fictícia/ }).click();
  await expect(lista.getByRole('link', { name: 'Prefeitura Fictícia' })).toHaveAttribute('href', '/processos/partes/901');
  // Trocar: atendido sem parte vai como id_atendido.
  await lista.getByRole('button', { name: 'Vincular à parte' }).nth(1).click();
  await expect(lista.getByText('Vinculado a')).toContainText('Prefeitura Fictícia');
  await lista.getByLabel('Parte para vincular a MUNICIPIO FICTICIO').fill('Fict');
  await expect(lista.getByRole('button', { name: /Prefeitura Fictícia/ })).toBeDisabled();
  await lista.getByRole('button', { name: /Atendida Fictícia/ }).click();
  await expect(lista.getByRole('link', { name: 'Atendida Fictícia' })).toBeVisible();
  // Desvincular.
  await lista.getByRole('button', { name: 'Vincular à parte' }).nth(1).click();
  await lista.getByRole('button', { name: 'Desvincular' }).click();
  await expect(lista.getByText('sem parte', { exact: true })).toHaveCount(2);
  expect(gravados).toEqual([{ id: 3, id_parte: null }, { id: 2, id_parte: 901 }, { id: 2, id_atendido: 55 }, { id: 2, id_parte: null }]);
  expect(state.errors).toEqual([]);
});

test('DJEN: editar o nome monitorado mantém a parte e mostra o 409', async ({ page }) => {
  const state = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const items = [{ tipo: 'parte', tribunais: ['TJMG'], ativo: true, automatico: false, ultimo_sucesso: null,
    unidade_id: 1, id: 3, valor: 'UNIV FICTICIA', parte: { id_parte: 7, nome: 'Universidade Fictícia', ativo: true } }];
  const gravados = [];
  await page.route('**/api/djen/monitoramentos**', async route => {
    const url = route.request().url();
    if (url.includes('/logs'))
      return route.fulfill({ json: { success: true, data: { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } } });
    if (route.request().method() === 'PATCH') {
      const corpo = route.request().postDataJSON();
      gravados.push(corpo);
      if (corpo.valor.includes('DUPLICADO'))
        return route.fulfill({ status: 409, json: { success: false, error: { message: 'Já monitorado nesta unidade' } } });
      items[0].valor = corpo.valor.toUpperCase();
      return route.fulfill({ json: { success: true, message: 'Monitoramento atualizado' } });
    }
    await route.fulfill({ json: { success: true, data: paginaMonitor(items, url) } });
  });
  await page.goto('/djen/monitoramento?aba=monitorados&tipo=parte');
  const lista = page.locator('section').filter({ hasText: 'Cada item usa a própria unidade' });
  await lista.getByRole('button', { name: 'Editar nome' }).click();
  const campo = lista.getByLabel('Novo nome para UNIV FICTICIA');
  await expect(campo).toHaveValue('UNIV FICTICIA');
  await campo.fill('Nome DUPLICADO');
  await lista.getByRole('button', { name: 'Salvar' }).click();
  await expect(page.getByText('Já monitorado nesta unidade')).toBeVisible();
  await expect(campo).toBeVisible();
  await campo.fill('Univ Fictícia UF');
  await lista.getByRole('button', { name: 'Salvar' }).click();
  await expect(lista.getByText('UNIV FICTÍCIA UF', { exact: true })).toBeVisible();
  await expect(lista.getByRole('link', { name: 'Universidade Fictícia' })).toBeVisible();
  expect(gravados).toEqual([{ valor: 'Nome DUPLICADO' }, { valor: 'Univ Fictícia UF' }]);
  expect(state.errors).toEqual([]);
});

test('DJEN: parte sem atendido sugerida pela origem pede o lado', async ({ page }) => {
  const state = await acervoSetup(page);
  state.items[1].numero_processo = '00000000120268130001';
  state.items[0].partes_sugeridas = [{id_parte:901,id_atendido:null,nome:'Município Fictício',estimada:false}];
  await page.goto('/djen');
  await page.getByRole('button',{name:'Revisar',exact:true}).first().click();
  await expect(page.getByRole('combobox',{name:'Parte da publicação 98001'})).toContainText('Município Fictício');
  const lado = page.getByRole('combobox',{name:'Lado na publicação 98001'});
  await expect(lado).toContainText('Escolha o lado');
  await expect(page.getByRole('button',{name:'Escolha o lado da parte'})).toBeDisabled();
  await lado.click();
  await page.getByRole('option',{name:'Adversário'}).click();
  await page.getByRole('button',{name:'Confirmar parte e importar'}).click();
  await expect(page.getByRole('link',{name:'Processo #71'})).toBeVisible();
  expect(state.actions[0].body).toMatchObject({ids:[98001],id_parte:901,lado:'adversario',sem_parte:false});
  expect(state.errors).toEqual([]);
});

test('DJEN: vincular à parte descarta busca antiga', async ({ page }) => {
  const state = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const items = [{ tipo: 'parte', tribunais: [], ativo: true, automatico: false, ultimo_sucesso: null, unidade_id: 1,
    id: 1, valor: 'JOSE FICTICIO', parte: null }];
  await page.route('**/api/djen/monitoramentos**', route => route.request().url().includes('/logs')
    ? route.fulfill({ json: { success: true, data: { items: [], total: 0, page: 1, per_page: 30, retencao_dias: 90 } } })
    : route.fulfill({ json: { success: true, data: paginaMonitor(items, route.request().url()) } }));
  const pendentes = {};
  const candidata = (id, nome) => ({ id_parte: id, id_atendido: null, nome, tipo: 'fisica', sem_triagem: false });
  await page.route('**/api/partes?q=**', route => {
    const q = new URL(route.request().url()).searchParams.get('q');
    pendentes[q] = () => route.fulfill({ json: { success: true, data: q === 'Maria'
      ? [candidata(1, 'Maria Fictícia')] : [candidata(2, 'Joana Fictícia'), candidata(3, 'José Fictício')] } });
  });
  await page.goto('/djen/monitoramento?aba=monitorados&tipo=parte');
  await page.getByRole('button', { name: 'Vincular à parte' }).click();
  const campo = page.getByLabel('Parte para vincular a JOSE FICTICIO');
  await campo.fill('Maria');
  await expect.poll(() => !!pendentes.Maria).toBe(true);
  await campo.fill('Joana');
  await expect.poll(() => !!pendentes.Joana).toBe(true);
  // Joana responde antes; a resposta atrasada de Maria não pode substituí-la.
  await pendentes.Joana();
  await expect(page.getByRole('button', { name: /Joana Fictícia/ })).toBeEnabled();
  await pendentes.Maria();
  await page.waitForTimeout(300);
  await expect(page.getByRole('button', { name: /Maria Fictícia/ })).toHaveCount(0);
  // Fechar invalida a busca em andamento.
  delete pendentes.Joana;
  await campo.fill('Joana ');
  await campo.fill('Joana');
  await expect.poll(() => !!pendentes.Joana).toBe(true);
  await page.getByRole('button', { name: 'Vincular à parte' }).click();
  await page.getByRole('button', { name: 'Vincular à parte' }).click();
  await pendentes.Joana();
  await page.waitForTimeout(300);
  await expect(page.getByRole('button', { name: /Joana Fictícia/ })).toHaveCount(0);
  expect(state.errors).toEqual([]);
});

test('DJEN lote sugerido: revisa seleção e exclui ambiguidades', async ({page}) => {
  const state = await acervoSetup(page);
  state.items[0].atendidos_sugeridos = [{id:42,nome:'UFMG'}];
  state.items[1].numero_processo = '00000000120268130001';
  state.items[1].atendidos_sugeridos = [{id:43,nome:'Homônimo'}, {id:44,nome:'Homônimo'}];
  await page.goto('/djen?nome_parte=UFMG');
  await page.getByRole('checkbox',{name:'Selecionar esta página'}).check();
  await page.getByRole('button',{name:'Importar',exact:true}).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toContainText('2 publicações para importar; 1 aguardam a escolha da parte');
  await expect(dialog.getByRole('combobox',{name:'Parte da publicação 98002'})).toContainText('Escolha a parte');
  await expect(dialog.getByRole('button',{name:'Confirmar importação (1)',exact:true})).toBeEnabled();
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await expect(dialog).toHaveCSS('opacity','1');
  await page.screenshot({path:'/tmp/djen-importar-lote.png',animations:'disabled'});
  expect(state.actions).toHaveLength(0);
  await dialog.getByRole('button',{name:/^Confirmar importação/}).click();
  await expect(dialog).toContainText('1 de 1 importadas');
  expect(state.actions).toHaveLength(1);
  expect(state.actions[0].body).toMatchObject({ids:[98001],id_atendido:42,sem_parte:false});
  expect(state.errors).toEqual([]);
});

test('DJEN lote sugerido: todo filtro pagina, divide lotes e retoma falha', async ({page}) => {
  const state = await acervoSetup(page);
  const items = Array.from({length:205},(_,i)=>({...state.items[0],id:i+1,id_djen:99000+i,
    numero_processo:String(i).padStart(20,'0'),atendidos_sugeridos:[{id:42,nome:'UFMG'}]}));
  const leituras=[], chamadas=[];
  let falhar=true;
  await page.route('**/api/djen/acervo?**',route=>{
    const p=new URL(route.request().url()).searchParams;
    leituras.push(Object.fromEntries(p));
    const n=Number(p.get('page')||1), tamanho=Number(p.get('per_page')||20);
    return route.fulfill({json:{success:true,data:{items:items.slice((n-1)*tamanho,n*tamanho),total:items.length,page:n,per_page:tamanho}}});
  });
  await page.route('**/api/djen/busca-parte/importar',route=>{
    const body=route.request().postDataJSON(); chamadas.push(body);
    if(chamadas.length===2 && falhar) {
      falhar=false;
      return route.fulfill({status:500,json:{success:false,error:{message:'Falha simulada'}}});
    }
    return route.fulfill({json:{success:true,data:state.importacao(body)}});
  });
  await page.goto('/djen?nome_parte=UFMG&tribunal=TRT3&situacao=nao_importada');
  await page.getByRole('button',{name:'Importar',exact:true}).click();
  const dialog=page.getByRole('dialog');
  await expect(dialog).toContainText('205 publicações para importar.');
  expect(chamadas).toHaveLength(0);
  expect(leituras.filter(p=>p.per_page==='100').map(p=>p.page)).toEqual(['1','2','3']);
  for(const p of leituras) expect(p).toMatchObject({nome_parte:'UFMG',tribunal:'TRT3',situacao:'nao_importada'});
  await dialog.getByRole('button',{name:/^Confirmar importação/}).click();
  await expect(dialog.getByRole('alert')).toContainText('Falha simulada');
  await expect(dialog).toContainText('100 de 205 importadas');
  await dialog.getByRole('button',{name:'Continuar importação'}).click();
  await expect(dialog).toContainText('205 de 205 importadas');
  expect(chamadas.map(c=>c.ids.length)).toEqual([100,100,100,5]);
  expect(chamadas[1].ids).toEqual(chamadas[2].ids);
  expect(chamadas[0].ids.some(id=>chamadas[2].ids.includes(id))).toBe(false);
  for(const body of chamadas) {
    expect(body).toMatchObject({id_atendido:42,sem_parte:false});
    expect(body).not.toHaveProperty('contexto_ids');
  }
  expect(state.errors).toEqual([]);
});

test('DJEN lote: parte por publicação, busca no catálogo e cadastro de parte nova', async ({page}) => {
  const state=await acervoSetup(page);
  state.items[1].numero_processo='00000000120268130001';
  state.items[0].partes_com_polo=[{nome:'ÓRGÃO FICTÍCIO - OF - BH',polo:'P'},{nome:'Fulano Fictício',polo:'A'}];
  state.items[1].partes=['Empresa Fictícia'];
  const buscas=[];
  await page.route('**/api/partes?**',route=>{
    buscas.push(new URL(route.request().url()).searchParams.get('q'));
    return route.fulfill({json:{success:true,data:[{id_parte:7,id_atendido:null,nome:'Empresa Fictícia Ltda',tipo:'juridica',sem_triagem:false}]}});
  });
  await page.goto('/djen');
  await page.getByRole('button',{name:'Importar',exact:true}).click();
  const dialog=page.getByRole('dialog');
  await expect(dialog).toContainText('2 aguardam a escolha da parte');
  await expect(dialog).toContainText('ÓRGÃO FICTÍCIO - OF - BH · Fulano Fictício');
  await expect(dialog.getByRole('button',{name:/^Confirmar importação/})).toBeDisabled();
  const linha=id=>dialog.locator('li').filter({has:page.getByRole('combobox',{name:`Parte da publicação ${id}`})});
  // Parte nova: nasce na importação, com o nome do DJEN como variação.
  await linha(98001).getByRole('button',{name:'Cadastrar nova parte',exact:true}).click();
  await expect(linha(98001).getByLabel('Nome da nova parte')).toHaveValue('ÓRGÃO FICTÍCIO - OF - BH');
  await linha(98001).getByLabel('Nome da nova parte').fill('Órgão Fictício');
  await page.screenshot({path:'/tmp/djen-lote-cadastro-parte.png'});
  await linha(98001).getByRole('combobox',{name:'Tipo da nova parte'}).click();
  await page.getByRole('option',{name:'Órgão público',exact:true}).click();
  await linha(98001).getByRole('button',{name:'Usar nova parte',exact:true}).click();
  await expect(dialog.getByRole('combobox',{name:'Parte da publicação 98001'})).toContainText('Órgão Fictício');
  // Parte do catálogo: vai pelo id_parte.
  await linha(98002).getByRole('button',{name:'Buscar parte',exact:true}).click();
  await linha(98002).getByLabel('Buscar parte ou atendido pelo nome').fill('Empresa');
  await linha(98002).getByRole('button',{name:/Empresa Fictícia Ltda/}).click();
  await expect(dialog.getByRole('combobox',{name:'Parte da publicação 98002'})).toContainText('Empresa Fictícia Ltda');
  expect(buscas).toContain('Empresa');
  expect(state.actions).toHaveLength(0);
  await dialog.getByRole('button',{name:'Confirmar importação (2)',exact:true}).click();
  await expect(dialog).toContainText('2 de 2 importadas');
  const corpos=state.actions.map(a=>a.body);
  expect(corpos).toContainEqual(expect.objectContaining({ids:[98001],lado:'representado',sem_parte:false,
    parte_nova:{tipo:'orgao_publico',nome:'Órgão Fictício'},variacoes:['ÓRGÃO FICTÍCIO - OF - BH']}));
  expect(corpos).toContainEqual(expect.objectContaining({ids:[98002],id_parte:7,lado:'representado',sem_parte:false}));
  for(const corpo of corpos) expect(corpo).not.toHaveProperty('id_atendido');
  await page.setViewportSize({width:390,height:844});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  expect(state.errors).toEqual([]);
});

async function cadastrarNaLinha(page, dialog, id, {nome, tipo, variacao}) {
  const linha=dialog.locator('li').filter({has:page.getByRole('combobox',{name:`Parte da publicação ${id}`})});
  await linha.getByRole('button',{name:'Cadastrar nova parte',exact:true}).click();
  await linha.getByLabel('Nome da nova parte').fill(nome);
  if(tipo){
    await linha.getByRole('combobox',{name:'Tipo da nova parte'}).click();
    await page.getByRole('option',{name:tipo,exact:true}).click();
  }
  if(variacao!==undefined) await linha.getByLabel(/Nome na publicação/).selectOption(variacao);
  return linha;
}

test('DJEN lote: homônimos cadastrados em linhas diferentes são partes diferentes', async ({page}) => {
  const state=await acervoSetup(page);
  state.items[1].numero_processo='00000000120268130001';
  state.items[0].partes=['PESSOA FICTICIA'];
  state.items[1].partes=['PESSOA FICTÍCIA DE TAL'];
  await page.goto('/djen');
  await page.getByRole('button',{name:'Importar',exact:true}).click();
  const dialog=page.getByRole('dialog');
  for(const [id,variacao] of [[98001,'PESSOA FICTICIA'],[98002,'PESSOA FICTÍCIA DE TAL']]){
    const linha=await cadastrarNaLinha(page,dialog,id,{nome:'Pessoa Fictícia',variacao});
    await linha.getByRole('button',{name:'Usar nova parte',exact:true}).click();
  }
  await dialog.getByRole('button',{name:'Confirmar importação (2)',exact:true}).click();
  await expect(dialog).toContainText('2 de 2 importadas');
  const corpos=state.actions.map(a=>a.body).sort((a,b)=>a.ids[0]-b.ids[0]);
  expect(corpos).toHaveLength(2);
  expect(corpos[0]).toMatchObject({ids:[98001],parte_nova:{tipo:'fisica',nome:'Pessoa Fictícia'},variacoes:['PESSOA FICTICIA']});
  expect(corpos[1]).toMatchObject({ids:[98002],parte_nova:{tipo:'fisica',nome:'Pessoa Fictícia'},variacoes:['PESSOA FICTÍCIA DE TAL']});
  expect(state.errors).toEqual([]);
});

test('DJEN lote: reaproveitar parte nova de outra linha soma as variações', async ({page}) => {
  const state=await acervoSetup(page);
  state.items[1].numero_processo='00000000120268130001';
  state.items[0].partes=['AUTARQUIA FICTICIA - AF'];
  state.items[1].partes=['PRESIDENTE DA AUTARQUIA FICTICIA - AF'];
  await page.goto('/djen');
  await page.getByRole('button',{name:'Importar',exact:true}).click();
  const dialog=page.getByRole('dialog');
  const primeira=await cadastrarNaLinha(page,dialog,98001,{nome:'Autarquia Fictícia',tipo:'Órgão público'});
  await primeira.getByRole('button',{name:'Usar nova parte',exact:true}).click();
  // Na outra linha, o operador escolhe a variação dela e reaproveita a parte preparada.
  const segunda=dialog.locator('li').filter({has:page.getByRole('combobox',{name:'Parte da publicação 98002'})});
  await segunda.getByRole('button',{name:'Cadastrar nova parte',exact:true}).click();
  await expect(segunda.getByLabel(/Nome na publicação/)).toHaveValue('PRESIDENTE DA AUTARQUIA FICTICIA - AF');
  await segunda.getByRole('button',{name:'Reaproveitar Autarquia Fictícia',exact:true}).click();
  await expect(dialog.getByRole('combobox',{name:'Parte da publicação 98002'})).toContainText('Autarquia Fictícia');
  await dialog.getByRole('button',{name:'Confirmar importação (2)',exact:true}).click();
  await expect(dialog).toContainText('2 de 2 importadas');
  expect(state.actions).toHaveLength(1);
  expect(state.actions[0].body).toMatchObject({ids:[98001,98002],parte_nova:{tipo:'orgao_publico',nome:'Autarquia Fictícia'},
    variacoes:['AUTARQUIA FICTICIA - AF','PRESIDENTE DA AUTARQUIA FICTICIA - AF']});
  expect(state.errors).toEqual([]);
});

test('DJEN lote: parte nova em mais de 100 publicações nasce uma vez e a retomada usa o id', async ({page}) => {
  const state=await acervoSetup(page);
  // Um processo novo com 205 publicações: a escolha numa linha vale para todas.
  const items=Array.from({length:205},(_,i)=>({...state.items[0],id:i+1,id_djen:99000+i,partes:['ÓRGÃO FICTÍCIO - OF']}));
  await page.route('**/api/djen/acervo?**',route=>{
    const p=new URL(route.request().url()).searchParams;
    const n=Number(p.get('page')||1),t=Number(p.get('per_page')||20);
    return route.fulfill({json:{success:true,data:{items:items.slice((n-1)*t,n*t),total:items.length,page:n,per_page:t}}});
  });
  const chamadas=[];
  await page.route('**/api/djen/busca-parte/importar',route=>{
    const body=route.request().postDataJSON(); chamadas.push(body);
    if(chamadas.length===1||chamadas.length===3)
      return route.fulfill({status:500,json:{success:false,error:{message:'Falha simulada'}}});
    return route.fulfill({json:{success:true,data:{...state.importacao(body),id_parte:body.parte_nova?901:null}}});
  });
  await page.goto('/djen');
  await page.getByRole('button',{name:'Importar',exact:true}).click();
  const dialog=page.getByRole('dialog');
  await expect(dialog).toContainText('205 publicações para importar; 205 aguardam');
  const linha=await cadastrarNaLinha(page,dialog,99000,{nome:'Órgão Fictício',tipo:'Órgão público'});
  await linha.getByRole('button',{name:'Usar nova parte',exact:true}).click();
  await dialog.getByRole('button',{name:'Confirmar importação (205)',exact:true}).click();
  await expect(dialog.getByRole('alert')).toContainText('Falha simulada');
  // Nada importado ainda: o operador confirma de novo.
  await dialog.getByRole('button',{name:'Confirmar importação (205)',exact:true}).click();
  await expect(dialog.getByRole('alert')).toContainText('Falha simulada');
  await expect(dialog).toContainText('100 de 205 importadas');
  await dialog.getByRole('button',{name:'Continuar importação'}).click();
  await expect(dialog).toContainText('205 de 205 importadas');
  expect(chamadas.map(c=>c.ids.length)).toEqual([100,100,100,100,5]);
  // Falha no primeiro envio: nada foi gravado, a parte nova vai de novo.
  for(const c of chamadas.slice(0,2)) expect(c).toMatchObject({parte_nova:{tipo:'orgao_publico',nome:'Órgão Fictício'},variacoes:['ÓRGÃO FICTÍCIO - OF']});
  expect(chamadas[1].ids).toEqual(chamadas[0].ids);
  // Depois de criada, os envios seguintes e a retomada usam o id devolvido.
  for(const c of chamadas.slice(2)){
    expect(c).toMatchObject({id_parte:901,lado:'representado'});
    expect(c).not.toHaveProperty('parte_nova');
  }
  expect(chamadas[3].ids).toEqual(chamadas[2].ids);
  expect(state.errors).toEqual([]);
});

test('DJEN lote: processo cadastrado depois da captura entra sem escolher parte', async ({page}) => {
  const state=await acervoSetup(page);
  // A captura não vinculou (id_processo nulo), mas o processo com o número já existe.
  state.items[0].processo_cadastrado=true;
  state.items[1].processo_cadastrado=true;
  await page.goto('/djen');
  await page.getByRole('button',{name:'Importar',exact:true}).click();
  const dialog=page.getByRole('dialog');
  await expect(dialog).toContainText('2 publicações para importar.');
  await expect(dialog.getByText('Processo já cadastrado: entra sem escolher parte.')).toHaveCount(2);
  await expect(dialog.getByRole('combobox',{name:/^Parte da publicação/})).toHaveCount(0);
  await dialog.getByRole('button',{name:'Confirmar importação (2)',exact:true}).click();
  await expect(dialog).toContainText('2 de 2 importadas');
  expect(state.actions).toHaveLength(1);
  expect(state.actions[0].body).toEqual({ids:[98001,98002]});
  await dialog.getByRole('button',{name:'Fechar',exact:true}).click();
  expect(state.errors).toEqual([]);
});

test('DJEN lote sugerido: não associa partes divergentes ao mesmo processo', async ({page}) => {
  const state=await acervoSetup(page);
  state.items[0].atendidos_sugeridos=[{id:42,nome:'Parte A'}];
  state.items[1].atendidos_sugeridos=[{id:43,nome:'Parte B'}];
  await page.goto('/djen');
  await page.getByRole('button',{name:'Importar',exact:true}).click();
  const dialog=page.getByRole('dialog');
  await expect(dialog).toContainText('2 aguardam a escolha da parte');
  await expect(dialog.getByRole('button',{name:/^Confirmar importação/})).toBeDisabled();
  expect(state.actions).toHaveLength(0);
  // Escolher numa linha vale para todas as do mesmo processo novo.
  await dialog.getByRole('combobox',{name:'Parte da publicação 98001'}).click();
  await page.getByRole('option',{name:'Parte A',exact:true}).click();
  await expect(dialog.getByRole('combobox',{name:'Parte da publicação 98002'})).toContainText('Parte A');
  await dialog.getByRole('button',{name:'Confirmar importação (2)',exact:true}).click();
  await expect(dialog).toContainText('2 de 2 importadas');
  expect(state.actions).toHaveLength(1);
  expect(state.actions[0].body).toMatchObject({ids:[98001,98002],id_atendido:42,lado:'representado'});
});

for(const tela of ['casos','djen']) test(`Paginação simétrica: ${tela}, filtros e tamanho preservados`,async({page})=>{
 const state=tela==='djen'?await acervoSetup(page):await setup(page);
 const endpoint=tela==='djen'?'djen/acervo':'caso';
 await page.route(`**/api/${endpoint}?**`,route=>{
  const p=new URL(route.request().url()).searchParams;
  const n=Number(p.get('page')||1),t=Number(p.get('per_page')||20);
  const item=tela==='djen'?{...state.items[0],partes:['UFMG'],atendidos_sugeridos:[{id:42,nome:'UFMG'}]}:caso;
  return route.fulfill({json:{success:true,data:{items:[item],total:205,page:n,per_page:t}}});
 });
 await page.goto(`/${tela}`);
 const paginacao=page.getByRole('navigation',{name:'Paginação',exact:true});
 await expect(paginacao).toContainText('Página 1 de 11');
 await expect(paginacao.getByRole('button',{name:'Primeira página',exact:true})).toBeDisabled();
 const campo=page.getByLabel(tela==='djen'?'Nome da parte':'Descrição, parte envolvida ou estagiário',{exact:true});
 await campo.fill('UFMG');
 const chave=tela==='djen'?'nome_parte':'search';
 await expect.poll(()=>new URL(page.url()).searchParams.get(chave)).toBe('UFMG');
 await paginacao.getByRole('button',{name:'Próxima página',exact:true}).click();
 await expect(paginacao).toContainText('Página 2 de 11');
 expect(new URL(page.url()).searchParams.get(chave)).toBe('UFMG');
 await page.getByLabel('Resultados por página').selectOption('50');
 await expect(paginacao).toContainText('Página 1 de 5');
 expect(new URL(page.url()).searchParams.get(chave)).toBe('UFMG');
 await paginacao.getByRole('button',{name:'Última página',exact:true}).click();
 await expect(paginacao).toContainText('Mostrando 201 a 205 de 205 resultados');
 await expect(paginacao.getByRole('button',{name:'Próxima página',exact:true})).toBeDisabled();
 await page.getByRole('button',{name:'Limpar filtros',exact:true}).click();
 await expect(campo).toHaveValue('');
 await expect(page.getByLabel('Resultados por página')).toHaveValue('50');
 await expect(paginacao).toContainText('Página 1 de 5');
 expect(new URL(page.url()).searchParams.get(chave)||'').toBe('');
 if(tela==='djen'){
  await expect(page.getByRole('columnheader',{name:'Parte sugerida'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Confirmar parte e importar'})).toHaveCount(0);
  await page.screenshot({path:'/tmp/djen-simetria-desktop.png',fullPage:true});
  await page.setViewportSize({width:390,height:844});
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
  await expect(page.getByRole('columnheader',{name:'Parte sugerida'})).toBeHidden();
  await page.getByRole('button',{name:'Revisar',exact:true}).click();
  await expect(page.getByRole('button',{name:'Confirmar parte e importar'})).toBeVisible();
  await page.screenshot({path:'/tmp/djen-simetria-mobile.png',fullPage:true});
 }
 expect(state.errors).toEqual([]);
});

test('DJEN: ícones na linha mostram parte e exigem confirmação para importar',async({page})=>{
 const state=await acervoSetup(page);
 state.items[0].atendidos_sugeridos=[{id:42,nome:'Universidade Federal de Minas Gerais'}];
 await page.goto('/djen');
 const parte=page.getByRole('button',{name:'Parte sugerida: Universidade Federal de Minas Gerais',exact:true});
 await expect(parte).toHaveAttribute('title','Parte sugerida: Universidade Federal de Minas Gerais');
 await parte.click();
 const dialog=page.getByRole('dialog');
 await expect(dialog).toContainText('Universidade Federal de Minas Gerais');
 expect(state.actions).toHaveLength(0);
 await page.keyboard.press('Escape');
 await page.getByRole('button',{name:'Importar publicação',exact:true}).first().click();
 expect(state.actions).toHaveLength(0);
 await dialog.getByRole('button',{name:'Confirmar parte e importar',exact:true}).click();
 await expect(page.getByRole('link',{name:'Processo #71'})).toBeVisible();
 expect(state.actions[0].body).toMatchObject({ids:[98001],id_atendido:42,sem_parte:false});
 await expect(page.getByRole('button',{name:'Importar publicação',exact:true})).toHaveCount(1);
 await page.getByRole('link',{name:'Ler publicação',exact:true}).first().click();
 await expect(page).toHaveURL(/\/djen\/acervo\/1\?/);
 expect(state.errors).toEqual([]);
});

test('DJEN: filtro múltiplo de tribunais persiste na paginação e no lote',async({page})=>{
 const state=await acervoSetup(page);
 state.items[0].atendidos_sugeridos=[{id:42,nome:'UFMG'}];
 const consultas=[];
 await page.route('**/api/djen/acervo?**',route=>{
  const p=new URL(route.request().url()).searchParams;
  consultas.push(Object.fromEntries(p));
  const n=Number(p.get('page')||1),t=Number(p.get('per_page')||20);
  return route.fulfill({json:{success:true,data:{items:state.items,total:40,page:n,per_page:t}}});
 });
 await page.goto('/djen');
 const trigger=page.getByRole('combobox',{name:'Tribunais',exact:true});
 await trigger.click();
 await page.getByRole('option',{name:'TJMG',exact:true}).click();
 await page.getByRole('option',{name:'TRT3',exact:true}).click();
 await page.keyboard.press('Escape');
 await expect(trigger).toContainText('TJMG, TRT3');
 await expect.poll(()=>new URL(page.url()).searchParams.get('tribunal')).toBe('TJMG,TRT3');
 await page.getByRole('button',{name:'Próxima página',exact:true}).click();
 await expect.poll(()=>new URL(page.url()).searchParams.get('page')).toBe('2');
 await expect(trigger).toContainText('TJMG, TRT3');
 await page.reload();
 await expect(trigger).toContainText('TJMG, TRT3');
 await page.getByRole('button',{name:'Importar',exact:true}).click();
 await expect(page.getByRole('dialog')).toContainText('2 publicações para importar.');
 expect(consultas.find(p=>p.per_page==='100')).toMatchObject({tribunal:'TJMG,TRT3'});
 await page.getByRole('button',{name:'Fechar',exact:true}).click();
 await page.getByRole('button',{name:'Limpar filtros',exact:true}).click();
 await expect(trigger).toHaveText('Todos os tribunais');
 expect(state.actions).toHaveLength(0);
 expect(state.errors).toEqual([]);
});

test('DJEN: importação simples escolhe alcance antes de confirmar',async({page})=>{
 const state=await acervoSetup(page);
 for(const item of state.items)item.atendidos_sugeridos=[{id:42,nome:'UFMG'}];
 await page.goto('/djen');
 await expect(page.getByRole('button',{name:'Importar',exact:true})).toHaveCount(1);
 await expect(page.getByRole('button',{name:'Mais ações',exact:true})).toHaveCount(0);
 await page.getByRole('checkbox',{name:'Selecionar publicação 98001'}).check();
 await page.getByRole('button',{name:'Importar',exact:true}).click();
 const dialog=page.getByRole('dialog');
 await expect(dialog.getByRole('radio',{name:'Selecionadas (1)',exact:true})).toBeChecked();
 await expect(dialog).toContainText('1 publicações para importar.');
 await dialog.getByRole('radio',{name:'Todas do filtro (2)',exact:true}).check();
 await expect(dialog).toContainText('2 publicações para importar.');
 expect(state.actions).toHaveLength(0);
 await dialog.getByRole('radio',{name:'Selecionadas (1)',exact:true}).check();
 await expect(dialog.getByRole('button',{name:'Confirmar importação (1)',exact:true})).toBeEnabled();
 await dialog.getByRole('button',{name:'Confirmar importação (1)',exact:true}).click();
 await expect(dialog).toContainText('1 de 1 importadas');
 expect(state.actions).toHaveLength(1);
 expect(state.actions[0].body).toMatchObject({ids:[98001],id_atendido:42,sem_parte:false});
 expect(state.errors).toEqual([]);
});

test('DJEN: polo da parte acompanha nome, paginação e importação',async({page})=>{
 const state=await acervoSetup(page);
 state.items[0].atendidos_sugeridos=[{id:42,nome:'UFMG'}];
 const consultas=[];
 await page.route('**/api/djen/acervo?**',route=>{
  const p=new URL(route.request().url()).searchParams;
  consultas.push(Object.fromEntries(p));
  return route.fulfill({json:{success:true,data:{items:state.items,total:40,page:Number(p.get('page')||1),per_page:Number(p.get('per_page')||20)}}});
 });
 await page.goto('/djen?nome_parte=UFMG');
 const polo=page.getByRole('combobox',{name:'Polo da parte',exact:true});
 await polo.click();
 await page.getByRole('option',{name:'Passivo',exact:true}).click();
 await expect.poll(()=>new URL(page.url()).searchParams.get('polo')).toBe('P');
 expect(new URL(page.url()).searchParams.get('nome_parte')).toBe('UFMG');
 await page.getByRole('button',{name:'Próxima página',exact:true}).click();
 await expect.poll(()=>new URL(page.url()).searchParams.get('page')).toBe('2');
 await expect(polo).toContainText('Passivo');
 await page.reload();
 await expect(polo).toContainText('Passivo');
 await page.getByRole('button',{name:'Importar',exact:true}).click();
 await expect(page.getByRole('dialog')).toContainText('2 publicações para importar.');
 expect(consultas.find(p=>p.per_page==='100')).toMatchObject({polo:'P',nome_parte:'UFMG'});
 await page.getByRole('button',{name:'Fechar',exact:true}).click();
 await page.getByRole('button',{name:'Limpar filtros',exact:true}).click();
 await expect(polo).toHaveText('Todos');
 expect(state.actions).toHaveLength(0);
 expect(state.errors).toEqual([]);
});

test('DJEN: exporta somente selecionadas com texto completo e CSV seguro', async ({ page }) => {
  const state = await acervoSetup(page);
  state.items[0].partes = ['João; "Silva"', '=HYPERLINK("https://example.invalid")'];
  state.items[0].nome_orgao = '=1+1';
  await page.route('**/api/djen/acervo/1', route => route.fulfill({ json: { success: true, data: {
    ...state.items[0], texto_plano: 'Intimação; "íntegra"\nSegunda linha.', link: null, link_certidao: null
  } } }));
  await page.goto('/djen');
  const exportar = page.getByRole('button', { name: 'Exportar selecionadas', exact: true });
  await expect(exportar).toBeDisabled();
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98001' }).check();
  const downloadPromise = page.waitForEvent('download');
  await exportar.click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^publicacoes-djen-\d{4}-\d{2}-\d{2}\.csv$/);
  const stream = await download.createReadStream();
  const chunks = [];
  for await (const chunk of stream) chunks.push(chunk);
  const csv = Buffer.concat(chunks).toString('utf8');
  expect(csv.startsWith('\uFEFF')).toBe(true);
  expect(csv).toContain('"98001";"05/11/2026"');
  expect(csv).not.toContain('98002');
  expect(csv).toContain('"0000000-00.2026.8.13.0001"');
  expect(csv).toContain('"\'=1+1"');
  expect(csv).toContain('João; ""Silva""');
  expect(csv).toContain('"Intimação; ""íntegra""\nSegunda linha."');
  expect(state.actions).toEqual([]);
  await expect(page.getByRole('checkbox', { name: 'Selecionar publicação 98001' })).toBeChecked();
});

test('DJEN: falha na exportação mantém seleção e permite tentar novamente', async ({ page }) => {
  await acervoSetup(page);
  await page.route('**/api/djen/acervo/2', route => route.fulfill({ status: 500, json: {
    success: false, error: { message: 'Falha ao obter publicação.' }
  } }));
  await page.goto('/djen');
  await page.getByRole('checkbox', { name: 'Selecionar esta página' }).check();
  const downloads = [];
  page.on('download', download => downloads.push(download));
  await page.getByRole('button', { name: 'Exportar selecionadas', exact: true }).click();
  await expect(page.getByText('Falha ao obter publicação.', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Exportar selecionadas', exact: true })).toBeEnabled();
  await expect(page.getByRole('checkbox', { name: 'Selecionar publicação 98002' })).toBeChecked();
  expect(downloads).toHaveLength(0);
});

async function acervoPaginado(page, quantidade = 3) {
  const state = await acervoSetup(page);
  const modelo = state.items[0];
  state.items.splice(0, state.items.length, ...Array.from({ length: quantidade }, (_, i) => ({
    ...modelo, id: i + 1, id_djen: 98001 + i
  })));
  const consultas = [];
  await page.route('**/api/djen/acervo?**', route => {
    const params = new URL(route.request().url()).searchParams;
    consultas.push(Object.fromEntries(params));
    const pagina = Number(params.get('page') || 1);
    const tamanho = Math.min(Number(params.get('per_page') || 2), quantidade === 3 ? 2 : 100);
    return route.fulfill({ json: { success: true, data: {
      items: state.items.slice((pagina - 1) * tamanho, pagina * tamanho),
      total: quantidade, page: pagina, per_page: tamanho
    } } });
  });
  return { ...state, consultas };
}

test('DJEN: selecionar todas exporta outras páginas respeitando filtros e exclusões', async ({ page }) => {
  const state = await acervoPaginado(page);
  await page.goto('/djen?tribunal=TJMG&nome_parte=João');
  await page.getByRole('checkbox', { name: 'Selecionar todas (3)', exact: true }).check();
  await expect(page.getByText('3 selecionadas', { exact: true })).toBeVisible();
  expect(state.consultas.filter(c => c.per_page === '100')).toEqual([]);
  await page.getByRole('checkbox', { name: 'Selecionar esta página', exact: true }).uncheck();
  await expect(page.getByText('1 selecionadas', { exact: true })).toBeVisible();
  const downloadPromise = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Exportar selecionadas', exact: true }).click();
  const download = await downloadPromise;
  const stream = await download.createReadStream();
  const chunks = [];
  for await (const chunk of stream) chunks.push(chunk);
  const csv = Buffer.concat(chunks).toString('utf8');
  expect(state.consultas.filter(c => c.per_page === '100')).toEqual([
    { tribunal: 'TJMG', nome_parte: 'João', per_page: '100', page: '1' },
    { tribunal: 'TJMG', nome_parte: 'João', per_page: '100', page: '2' }
  ]);
  expect(csv).toContain('"98003";');
  expect(csv).not.toContain('"98001";');
  expect(csv).not.toContain('"98002";');
  await page.getByRole('checkbox', { name: 'Selecionar todas (3)', exact: true }).check();
  await expect(page.getByText('3 selecionadas', { exact: true })).toBeVisible();
  await page.getByRole('checkbox', { name: 'Selecionar todas (3)', exact: true }).uncheck();
  await expect(page.getByText('Nenhuma selecionada', { exact: true })).toBeVisible();
});

test('DJEN: selecionar todas inclui outras páginas na importação e divide descarte em lotes', async ({ page }) => {
  const state = await acervoPaginado(page, 101);
  await page.goto('/djen');
  await page.getByRole('checkbox', { name: 'Selecionar todas (101)', exact: true }).check();
  await expect(page.getByText('101 selecionadas', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Importar', exact: true }).click();
  await expect(page.getByRole('radio', { name: 'Selecionadas (101)', exact: true })).toBeChecked();
  await page.getByRole('button', { name: 'Fechar', exact: true }).click();
  await page.getByRole('button', { name: 'Descartar', exact: true }).click();
  await expect.poll(() => state.actions.length).toBe(2);
  expect(state.actions.map(a => a.body.ids.length)).toEqual([100, 1]);
  expect(new Set(state.actions.flatMap(a => a.body.ids)).size).toBe(101);
  await expect(page.getByText('Nenhuma selecionada', { exact: true })).toBeVisible();
});

test('DJEN: falha ao carregar seleção completa não exporta parcialmente e preserva exclusões', async ({ page }) => {
  await acervoPaginado(page);
  await page.goto('/djen');
  await page.route('**/api/djen/acervo?**', async route => {
    if (new URL(route.request().url()).searchParams.get('page') !== '2') return route.fallback();
    await route.fulfill({ status: 500, json: { success: false, error: { message: 'Falha na segunda página.' } } });
  });
  await page.getByRole('checkbox', { name: 'Selecionar todas (3)', exact: true }).check();
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98002' }).uncheck();
  const downloads = [];
  page.on('download', download => downloads.push(download));
  await page.getByRole('button', { name: 'Exportar selecionadas', exact: true }).click();
  await expect(page.getByText('Falha na segunda página.', { exact: true })).toBeVisible();
  await expect(page.getByText('2 selecionadas', { exact: true })).toBeVisible();
  await expect(page.getByRole('checkbox', { name: 'Selecionar publicação 98001' })).toBeChecked();
  await expect(page.getByRole('checkbox', { name: 'Selecionar publicação 98002' })).not.toBeChecked();
  expect(downloads).toHaveLength(0);
});

test('DJEN: selecionar mais de 16 mil é imediato e não consulta outras páginas', async ({ page }) => {
  const state = await acervoPaginado(page, 16001);
  await page.goto('/djen');
  await expect(page.getByRole('checkbox', { name: 'Selecionar todas (16001)', exact: true })).toBeVisible();
  const consultasIniciais = state.consultas.length;
  await page.getByRole('checkbox', { name: 'Selecionar todas (16001)', exact: true }).check();
  await expect(page.getByText('16001 selecionadas', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Exportar selecionadas', exact: true })).toBeEnabled();
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98001' }).uncheck();
  await expect(page.getByText('16000 selecionadas', { exact: true })).toBeVisible();
  expect(state.consultas).toHaveLength(consultasIniciais);
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98001' }).check();
  await expect(page.getByText('16001 selecionadas', { exact: true })).toBeVisible();
  await page.getByRole('checkbox', { name: 'Selecionar todas (16001)', exact: true }).uncheck();
  await expect(page.getByText('Nenhuma selecionada', { exact: true })).toBeVisible();
  expect(state.consultas).toHaveLength(consultasIniciais);
});

test('DJEN: importar seleção completa respeita exclusões e mudar filtros limpa seleção', async ({ page }) => {
  const state = await acervoPaginado(page);
  await page.goto('/djen');
  await page.getByRole('checkbox', { name: 'Selecionar todas (3)', exact: true }).check();
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98002' }).uncheck();
  await importarSemParte(page);
  await expect.poll(() => state.actions.length).toBe(1);
  expect(state.actions[0].body.ids).toEqual([98001, 98003]);
  await page.getByRole('checkbox', { name: 'Selecionar todas (3)', exact: true }).check();
  await page.getByLabel('Número do processo', { exact: true }).fill('123');
  await expect(page).toHaveURL(/numero_processo=123/);
  await expect(page.getByText('Nenhuma selecionada', { exact: true })).toBeVisible();
});

test('DJEN: ajuda das variações fica no tooltip e os campos ficam alinhados', async ({page}) => {
 await acervoSetup(page);
 await page.setViewportSize({width:1440,height:1000});
 await page.goto('/djen');
 const nome=await page.getByLabel('Nome da parte',{exact:true}).boundingBox();
 const variacoes=await page.getByLabel('Variações do nome',{exact:true}).boundingBox();
 expect(Math.abs((nome.y+nome.height)-(variacoes.y+variacoes.height))).toBeLessThan(2);
 expect(Math.abs(nome.height-variacoes.height)).toBeLessThan(2);
 await expect(page.getByRole('tooltip')).toHaveCount(0);
 await page.getByRole('button',{name:'Como informar variações do nome'}).hover();
 await expect(page.getByRole('tooltip')).toContainText('Separe por ponto e vírgula');
 await page.getByRole('heading',{name:'Publicações do DJEN'}).hover();
 await expect(page.getByRole('tooltip')).toHaveCount(0);
 await page.getByRole('region',{name:'Filtros de publicações'}).screenshot({path:'/tmp/gl-filtros-alinhados.png'});
});

async function acervoComSugestao(page) {
  const state = await acervoSetup(page);
  state.items[0].sugestao = 'interessa';
  state.items[1].sugestao = 'nao_interessa';
  const consultas = [];
  await page.route(u => u.pathname === '/api/djen/acervo', route => {
    const url = new URL(route.request().url());
    consultas.push(Object.fromEntries(url.searchParams));
    const filtro = url.searchParams.get('sugestao');
    const lista = state.items.filter(i => !filtro || i.sugestao === filtro);
    return route.fulfill({ json: { success: true, data: { items: lista, total: lista.length, page: 1, per_page: 20, sugestao: { ativa: true, atualizando: true } } } });
  });
  return { ...state, consultas };
}

test('DJEN: Publicações sem modelo não mostra selo, filtro nem ordem da sugestão', async ({ page }) => {
  const state = await acervoSetup(page);
  await page.goto('/djen');
  await expect(page.getByRole('checkbox', { name: 'Selecionar publicação 98001' })).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Sugestão', exact: true })).toHaveCount(0);
  await expect(page.getByRole('combobox', { name: 'Ordem', exact: true })).toHaveCount(0);
  await expect(page.getByText(/^Sugestão: /)).toHaveCount(0);
  expect(state.errors).toEqual([]);
});

test('DJEN: selo, filtro e ordem da sugestão; descarte sob filtro pede confirmação', async ({ page }) => {
  const state = await acervoComSugestao(page);
  await page.goto('/djen');
  await expect(page.getByText('Sugestão: interessa', { exact: true })).toBeVisible();
  await expect(page.getByText('Sugestão: não interessa', { exact: true })).toBeVisible();
  await expect(page.getByText(/^Atualizando sugestões/)).toBeVisible();
  await page.screenshot({ path: '/tmp/djen-sugestao-publicacoes.png', fullPage: true });
  await page.getByRole('combobox', { name: 'Sugestão', exact: true }).click();
  await page.getByRole('option', { name: 'Sugestão: não interessa', exact: true }).click();
  await expect(page).toHaveURL(/sugestao=nao_interessa/);
  await expect(page.getByText('Filtrando pela sugestão do modelo, que erra.', { exact: true })).toBeVisible();
  await expect(page.getByRole('checkbox', { name: 'Selecionar publicação 98001' })).toHaveCount(0);
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98002' }).check();
  await page.getByRole('button', { name: 'Descartar', exact: true }).click();
  const dialogo = page.getByRole('alertdialog');
  await expect(dialogo).toContainText('Descartar 1 publicação?');
  await expect(dialogo).toContainText('Cada descarte ensina o modelo no próximo treino.');
  await page.screenshot({ path: '/tmp/djen-sugestao-confirmacao.png' });
  await dialogo.getByRole('button', { name: 'Cancelar', exact: true }).click();
  expect(state.actions).toEqual([]);
  await page.getByRole('button', { name: 'Descartar', exact: true }).click();
  await page.getByRole('alertdialog').getByRole('button', { name: 'Descartar 1', exact: true }).click();
  await expect.poll(() => state.actions.length).toBe(1);
  expect(state.actions[0]).toEqual({ path: '/api/djen/acervo/descartar', body: { ids: [98002] } });
  await page.getByRole('button', { name: 'Remover filtro', exact: true }).click();
  await expect.poll(() => new URL(page.url()).searchParams.has('sugestao')).toBe(false);
  await page.getByRole('combobox', { name: 'Ordem', exact: true }).click();
  await page.getByRole('option', { name: 'Sugestão de interesse primeiro', exact: true }).click();
  await expect(page).toHaveURL(/ordem=sugestao/);
  await expect.poll(() => state.consultas.at(-1)?.ordem).toBe('sugestao');
  expect(state.errors).toEqual([]);
});

const contagensSugestao = { exemplos: 40, interessa: 30, nao_interessa: 10, processos: 12, processos_interessa: 9, processos_nao_interessa: 3, humanos_interessa: 5, humanos_nao_interessa: 2 };
const medidas = (vp, fp, fn, vn) => ({ n: vp + fp + fn + vn, interessa: vp + fn, nao_interessa: fp + vn, vp, fp, fn, vn,
  precisao: { acertos: vp, de: vp + fp }, cobertura: { acertos: vp, de: vp + fn }, poucos: vp + fp + fn + vn < 20 });

test('DJEN: sugestão de relevância sem modelo mostra o que falta e pede treino', async ({ page }) => {
  const state = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const situacao = { modelo: null, treino_ativo: null, treinos: [], contagens: contagensSugestao,
    faltam: [{ chave: 'exemplos', descricao: 'exemplos elegíveis', atual: 40, minimo: 200 },
      { chave: 'nao_interessa', descricao: 'exemplos de não interessa', atual: 10, minimo: 50 }],
    minimos: {}, decisoes_novas: null, n_retreino: 100, atualizacao: null };
  const pedidos = [];
  await page.route('**/api/djen/sugestao', route => route.fulfill({ json: { success: true, data: situacao } }));
  await page.route('**/api/djen/sugestao/treinar', route => {
    pedidos.push(route.request().method());
    situacao.treino_ativo = { id: 1, motivo: 'manual', status: 'na_fila', etapa: 'Na fila', etapas_concluidas: 0, solicitado_em: '2026-12-15T12:00:00',
      iniciado_em: null, finalizado_em: null, logs: [{ horario: '2026-12-15T12:00:00', etapa: 'Na fila', mensagem: 'Treino solicitado; aguardando o worker.' }], metricas: null, erro: null };
    return route.fulfill({ status: 202, json: { success: true, data: situacao.treino_ativo } });
  });
  await page.goto('/djen/sugestao');
  await expect(page.getByRole('heading', { name: 'Sugestão de relevância', level: 1 })).toBeVisible();
  await expect(page.getByText('Ainda não há modelo nesta unidade.', { exact: true })).toBeVisible();
  await expect(page.getByRole('row', { name: 'exemplos elegíveis 40 200' })).toBeVisible();
  await expect(page.getByText('O primeiro treino automático acontece quando houver exemplos suficientes.')).toBeVisible();
  // A ajuda abre pelo teclado.
  await expect(page.getByText('Ela erra; a decisão é sempre de quem lê.')).not.toBeVisible();
  await page.getByText('Como a sugestão funciona', { exact: true }).focus();
  await page.keyboard.press('Enter');
  await expect(page.getByText('Ela erra; a decisão é sempre de quem lê.')).toBeVisible();
  await page.getByRole('button', { name: 'Treinar agora', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Treino em curso' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Treino em andamento', exact: true })).toBeDisabled();
  expect(pedidos).toEqual(['POST']);
  await page.screenshot({ path: '/tmp/djen-sugestao-sem-modelo.png', fullPage: true });
  expect(state.errors).toEqual([]);
});

test('DJEN: sugestão de relevância com modelo explica resultados e histórico', async ({ page }) => {
  const state = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  const metricas = {
    algoritmo: 'TF-IDF + regressão logística', contagens: { ...contagensSugestao, exemplos: 260, interessa: 160, nao_interessa: 100, processos: 45 },
    excluidos: { processo_sem_nome_monitorado: 30, sem_texto: 10 }, fatias: { maior_processo_antes: 0.2, maior_processo_depois: 0.1, acima_do_teto_por_humanos: 1 },
    origens: { busca_parte: 80, vinculo_automatico: 60, descarte: 100, vinculo_manual: 20 }, vias: { nome: 200, oab: 60 }, exatidao: { exata: 230, estimada: 30 },
    avaliacao: { principal: medidas(45, 5, 3, 45), referencia_sempre_interessa: { precisao: { acertos: 48, de: 98 }, cobertura: { acertos: 48, de: 48 } },
      automatico: medidas(50, 0, 10, 0), processo_cita_nome: medidas(0, 0, 0, 0), por_via: { nome: medidas(40, 4, 3, 40), oab: medidas(55, 1, 10, 5), 'nome+oab': medidas(0, 0, 0, 0) },
      por_origem: { busca_parte: medidas(30, 2, 1, 0), descarte: medidas(0, 3, 0, 40), vinculo_manual: medidas(0, 0, 0, 0) }, por_exatidao: { exata: medidas(90, 5, 10, 40), estimada: medidas(5, 0, 3, 5) }, todos: medidas(95, 5, 13, 45) },
    por_data: { disponivel: false, motivo: 'Depois de separar os processos, o teste ficou com 12 de interessa e 8 de não interessa; são necessários 20 de cada.', corte: '2026-10-01', ate: '2026-12-10', treino: 200, teste: 20, retirados_do_teste: 5 },
    concordancia: { decisoes: 0, coincidiram: 0 }, avisos: [] };
  const treino = { id: 3, motivo: 'automatico', status: 'concluido', etapa: 'Concluído', etapas_concluidas: 6, solicitado_em: '2026-12-14T12:00:00', iniciado_em: '2026-12-14T12:00:05',
    finalizado_em: '2026-12-14T12:01:00', logs: [], metricas, erro: null };
  const falho = { ...treino, id: 2, motivo: 'manual', status: 'insuficiente', etapa: 'Exemplos insuficientes', solicitado_em: '2026-12-10T12:00:00',
    metricas: { insuficiente: { faltam: [{ chave: 'processos', descricao: 'processos distintos', atual: 20, minimo: 30 }] } } };
  // Recusa pela distribuição nas rodadas: sem lista de faltas, vale a mensagem do log.
  const semDobras = { ...falho, id: 1, solicitado_em: '2026-12-08T12:00:00', metricas: { insuficiente: { detalhe: 'n_splits' } },
    logs: [{ horario: '2026-12-08T12:00:09', etapa: 'Exemplos insuficientes', mensagem: 'A separação por processo não deixou as duas classes em todas as rodadas.' }] };
  await page.route('**/api/djen/sugestao', route => route.fulfill({ json: { success: true, data: {
    modelo: { id: 9, criado_em: '2026-12-14T12:01:00', treino_id: 3, metricas }, treino_ativo: null, treinos: [treino, falho, semDobras], contagens: contagensSugestao,
    faltam: [], minimos: {}, decisoes_novas: 59, n_retreino: 100, atualizacao: { total: 10, feitas: 10 } } } }));
  await page.goto('/djen/sugestao');
  await expect(page.getByText(/^Modelo ativo desde 14\/12\/2026/)).toBeVisible();
  await expect(page.getByText('Próximo treino automático após 100 decisões novas de pessoas (faltam 41).')).toBeVisible();
  await expect(page.getByText('Os números principais valem para publicações importadas, vinculadas à mão ou descartadas por pessoas.')).toBeVisible();
  await expect(page.getByText('Precisão: 45 de 50', { exact: true })).toBeVisible();
  await expect(page.getByText('Cobertura (revocação): 45 de 48', { exact: true })).toBeVisible();
  await expect(page.getByRole('region', { name: 'Resultados do modelo ativo' })).toContainText('marcar tudo como interessa acertaria 48 de 48 na cobertura e 48 de 98 na precisão');
  await expect(page.getByRole('row', { name: /^Vínculo automático 60/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /^Importadas por pessoas 33 30 de 32 30 de 31/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /^Descartadas por pessoas 43/ })).toBeVisible();
  await expect(page.getByRole('row', { name: /^Vinculadas à mão/ })).toHaveCount(0);
  await expect(page.getByText(/de 45 processos \(9 com interessa e 3 com não interessa\)/)).toBeVisible();
  await expect(page.getByRole('region', { name: 'Resultados do modelo ativo' })).toContainText('tinha 20% da base; depois do limite de 10% por processo, 10%. 1 processo continua acima do limite só com decisões de pessoas');
  await expect(page.getByRole('row', { name: /^Origem estimada 13 .* poucos exemplos, só indicativo$/ })).toBeVisible();
  await expect(page.getByText(/^Indisponível: Depois de separar os processos/)).toBeVisible();
  const historico = page.getByRole('region', { name: 'Histórico' });
  await expect(historico.getByRole('row', { name: /Automático Concluído 45 de 50 45 de 48/ })).toBeVisible();
  await expect(historico.getByText('Faltaram: processos distintos (20 de 30).')).toBeVisible();
  await expect(historico.getByText('A separação por processo não deixou as duas classes em todas as rodadas.')).toBeVisible();
  await expect(historico.getByText('14/12/2026', { exact: false })).toBeVisible();
  await expect(page.getByText(/F1/)).toHaveCount(0);
  await page.screenshot({ path: '/tmp/djen-sugestao-com-modelo.png', fullPage: true });
  // Celular: as tabelas rolam dentro do cartão, a página não ganha rolagem lateral.
  await page.setViewportSize({ width: 390, height: 844 });
  await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  // Colunas separadas: nenhum texto de célula a menos de 8 px do texto da célula vizinha.
  const menorVao = await page.evaluate(() => {
    const caixa = celula => { const r = document.createRange(); r.selectNodeContents(celula); return r.getBoundingClientRect(); };
    let menor = Infinity;
    for (const linha of document.querySelectorAll('main table tr')) {
      const textos = [...linha.cells].filter(c => c.textContent.trim() && c.checkVisibility()).map(caixa);
      for (let i = 1; i < textos.length; i++) menor = Math.min(menor, textos[i].left - textos[i - 1].right);
    }
    return menor;
  });
  expect(menorVao).toBeGreaterThanOrEqual(8);
  expect(state.errors).toEqual([]);
});

test('DJEN: rota antiga do acervo para treino leva à sugestão de relevância', async ({ page }) => {
  const state = await setup(page, { user: { ...user, tenant: { sigla: 'ENS', djen_ativo: true } } });
  await page.route('**/api/djen/sugestao', route => route.fulfill({ json: { success: true, data: {
    modelo: null, treino_ativo: null, treinos: [], contagens: contagensSugestao, faltam: [], minimos: {}, decisoes_novas: null, n_retreino: 100, atualizacao: null } } }));
  await page.goto('/djen/classificacao?contexto_id=1');
  await expect(page).toHaveURL(/\/djen\/sugestao\?substituida=1$/);
  await expect(page.getByText(/A tela “Acervo para treino” foi substituída por esta/)).toBeVisible();
  expect(state.errors).toEqual([]);
});

test('Sobre: versão, licença e links; menu DJEN em ordem', async ({ page }) => {
  await setup(page, { user: { ...user, urole: 'admin', tenant: { sigla: 'ENS', djen_ativo: true } } });
  await page.goto('/sobre');
  await expect(page.getByRole('heading', { name: 'Sobre', level: 1 })).toBeVisible();
  await expect(page.getByText('Gestão Legal 3.5.527')).toBeVisible();
  await expect(page.getByRole('link', { name: 'GNU AGPL 3.0' })).toHaveAttribute('href', 'https://www.gnu.org/licenses/agpl-3.0.html');
  await expect(page.getByRole('link', { name: 'https://github.com/LabP2/gestaolegal' })).toHaveAttribute('href', 'https://github.com/LabP2/gestaolegal');
  await expect(page.getByRole('link', { name: 'LabP2', exact: true })).toHaveAttribute('href', 'https://labp2.direito.ufmg.br/');
  await expect(page.locator('[data-sidebar="menu-button"][href="/sobre"]')).toHaveText('Sobre');
  await page.getByRole('button', { name: 'DJEN' }).click();
  const djen = page.locator('a[href^="/djen"]');
  await expect(djen).toHaveText(['Publicações', 'Busca e monitoramento', 'Sugestão de relevância']);
});

test('Aviso de demonstração: ausente no login e no painel sem DEMO_MODE', async ({ page }) => {
  const aviso = page.getByTestId('aviso-demo');
  await setup(page);
  await page.goto('/login');
  await expect(page.getByRole('heading', { name: 'Acesse sua conta' })).toBeVisible();
  await expect(aviso).toHaveCount(0);
  await page.goto('/sobre');
  await expect(page.getByRole('heading', { name: 'Sobre', level: 1 })).toBeVisible();
  await expect(aviso).toHaveCount(0);
});

test('Aviso de demonstração: aparece no login e no topo do painel com DEMO_MODE', async ({ page }) => {
  const aviso = page.getByTestId('aviso-demo');
  await setup(page, { demo: true });
  await page.goto('/login');
  await expect(aviso).toHaveText('Ambiente de demonstração: os dados são apagados todos os dias à 0h. Não envie documentos nem dados reais.');
  await page.goto('/sobre');
  await expect(page.getByRole('heading', { name: 'Sobre', level: 1 })).toBeVisible();
  await expect(aviso).toHaveText(/apagados todos os dias à 0h/);
});

test('DJEN na demonstração: nota de publicações fictícias só com DEMO_MODE', async ({ page }) => {
  const state = await acervoSetup(page);
  await page.route('**/api/ambiente', route => route.fulfill({ json: { success: true, data: { demo: true } } }));
  await page.goto('/djen');
  await expect(page.getByTestId('aviso-djen-demo')).toHaveText(/Demonstração: as publicações do DJEN são fictícias e a consulta ao DJEN real está desativada/);
  expect(state.errors).toEqual([]);
});

test('DJEN fora da demonstração: sem nota de publicações fictícias', async ({ page }) => {
  const state = await acervoSetup(page);
  await page.goto('/djen');
  await expect(page.getByRole('checkbox', { name: 'Selecionar publicação 98001' })).toBeVisible();
  await expect(page.getByTestId('aviso-djen-demo')).toHaveCount(0);
  expect(state.errors).toEqual([]);
});
async function setupProcesso(page, falhar = false) {
  const estado = {
    processo: { id: 51, id_caso: 21, unidade_id: 1, especie: "Ação", numero: null, identificacao: "Processo Teste", link: null, status: true, id_criado_por: 1, etiquetas: [], total_publicacoes: 0,
      partes: [{ id: 1, id_parte: 7, nome: "Pessoa Teste", tipo: "fisica", id_atendido: 11, polo: "ativo", lado: "representado",
        sem_triagem: false, pode_editar: true, ficha_visivel: true, origem: "processo" }] },
    enviado: null,
    errors: (await setup(page)).errors,
  };
  await page.route("**/api/processos/51", async (route) => {
    const req = route.request();
    if (req.method() === "PUT") {
      if (falhar)
        return route.fulfill({ status: 400, json: { success: false, error: { message: "Link recusado" } } });
      estado.enviado = req.postDataJSON();
      Object.assign(estado.processo, estado.enviado);
    }
    return route.fulfill({ json: { success: true, data: estado.processo } });
  });
  await page.route("**/api/processos/51/etiquetas", (route) =>
    route.fulfill({ json: { success: true, data: [] } }));
  await page.route("**/api/etiquetas", (route) =>
    route.fulfill({ json: { success: true, data: [] } }));
  return estado;
}
for (const pode of [true, false]) {
  test(`caso: Editar do processo ${pode ? "aparece para quem participa" : "some para quem não participa"}`, async ({ page }) => {
    const { errors } = await setup(page, {
      caso: { ...caso, pode_editar_processos: pode, processos: [{ id: 51, especie: "Ação", numero: null, status: true, id_caso: 21 }] },
    });
    await page.goto("/casos/21?aba=processos");
    await expect(page.getByRole("link", { name: "Ação", exact: true })).toBeVisible();
    await expect(page.locator('button[title="Editar"]')).toHaveCount(pode ? 1 : 0);
    expect(errors).toEqual([]);
  });
}
test("processo de caso: salvar volta para a visualização com o valor novo e um aviso só", async ({ page }) => {
  const estado = await setupProcesso(page);
  const { errors } = estado;
  await page.goto("/processos/51");
  await page.locator('a[href="/processos/51/editar"]').click();
  await page.locator('[name="link"]').fill("https://www.tjmg.jus.br");
  await page.getByRole("button", { name: "Salvar Alterações" }).click();
  await expect(page).toHaveURL(/\/processos\/51$/);
  // Processo de caso também edita as partes (F3 do PR #467): seguem no PUT como estavam.
  expect(estado.enviado.partes).toEqual([{ id_parte: 7, polo: "ativo", lado: "representado" }]);
  await expect(page.locator('a[href="https://www.tjmg.jus.br"]')).toBeVisible();
  await expect(page.locator("[data-sonner-toast]")).toHaveCount(1);
  expect(errors).toEqual([]);
});
test("processo de caso: diálogo do caso carrega e grava as partes (F3)", async ({ page }) => {
  const { errors } = await setup(page, {
    caso: { ...caso, pode_editar_processos: true, processos: [{ id: 51, especie: "Ação", numero: null, status: true, id_caso: 21 }] },
  });
  let enviado;
  const detalhe = {
    id: 51, id_caso: 21, unidade_id: 1, especie: "Ação", numero: null, status: true, id_criado_por: 1,
    etiquetas: [], total_publicacoes: 0,
    partes: [{ id: 1, id_parte: 7, nome: "Pessoa Teste", tipo: "fisica", id_atendido: 11, polo: null, lado: "representado",
      sem_triagem: false, pode_editar: true, ficha_visivel: true, origem: "processo" }],
  };
  await page.route("**/api/processos/51", async (route) => {
    if (route.request().method() === "PUT") enviado = route.request().postDataJSON();
    await route.fulfill({ json: { success: true, data: detalhe } });
  });
  await page.goto("/casos/21?aba=processos");
  await page.locator('button[title="Editar"]').click();
  const dialogo = page.getByRole("dialog");
  await expect(dialogo.getByLabel("Lado de Pessoa Teste")).toHaveText(/Representado/);
  await dialogo.getByLabel("Polo de Pessoa Teste").click();
  await page.getByRole("option", { name: /ativo/i }).click();
  await dialogo.getByRole("button", { name: "Salvar Alterações" }).click();
  await expect.poll(() => enviado).toBeTruthy();
  expect(enviado.partes).toEqual([{ id_parte: 7, polo: "ativo", lado: "representado" }]);
  expect(errors).toEqual([]);
});
test("processo de caso: erro ao salvar mantém a edição e mostra um aviso só", async ({ page }) => {
  await setupProcesso(page, true);
  await page.goto("/processos/51/editar");
  await page.locator('[name="link"]').fill("javascript:alert(1)");
  await page.getByRole("button", { name: "Salvar Alterações" }).click();
  await expect(page.locator("[data-sonner-toast]")).toContainText(["Link recusado"]);
  await expect(page.locator("[data-sonner-toast]")).toHaveCount(1);
  await expect(page).toHaveURL(/\/editar$/);
});
test("edição de usuário leva à troca de senha sem pedir confirmação quando nada mudou", async ({ page }) => {
  await setup(page, { user2: { ...structuredClone(user), id: 2, nome: "Outra Pessoa" } });
  let confirmacoes = 0;
  page.on("dialog", (d) => { confirmacoes++; d.accept(); });
  await page.goto("/usuarios/2/editar");
  await expect(page.locator('[name="nome"]')).toHaveValue("Outra Pessoa");
  await page.getByRole("link", { name: "Alterar Senha" }).click();
  await expect(page).toHaveURL(/\/usuarios\/2\/alterar-senha$/);
  expect(confirmacoes).toBe(0);
});

const dashboardDados = {
  totais: { casos: 12, orientacoes: 8, usuarios_ativos: 5 },
  carga: [
    { id_usuario: 2, nome: "Ana", ativos: 10, aguardando: 3, total: 13, disponivel: true },
    { id_usuario: 3, nome: "Bruno", ativos: 5, aguardando: 1, total: 6, disponivel: false },
    { id_usuario: 4, nome: "Caio", ativos: 0, aguardando: 0, total: 0, disponivel: true },
  ],
  sem_estagiario: 4,
  casos_por_area: [{ area_direito: "civel", quantidade: 12 }],
  orientacoes_por_area: [{ area_direito: "penal", quantidade: 8 }],
  opcoes: {
    orientadores: [{ id: 9, nome: "Olívia" }],
    estagiarios: [
      { id: 2, nome: "Ana" },
      { id: 3, nome: "Bruno" },
      { id: 4, nome: "Caio" },
    ],
  },
};
const serieDados = {
  itens: [
    { periodo: "2026-01", quantidade: 7, suprimido: false },
    { periodo: "2026-02", quantidade: 5, suprimido: false },
  ],
  total: 12,
};
const distribuicoesDados = {
  area: [{ chave: "civel", quantidade: 12, suprimido: false }],
  situacao: [
    { chave: "ativo", quantidade: 9, suprimido: false },
    { chave: "outra", quantidade: 3, suprimido: false },
  ],
  autor: [
    { chave: "9", rotulo: "Olívia", quantidade: 6, suprimido: false },
    { chave: "desconhecido", quantidade: 2, suprimido: false },
  ],
  sexo: [
    { chave: "F", quantidade: 120, suprimido: false },
    { chave: "M", quantidade: null, suprimido: true },
  ],
  raca: [
    { chave: "branca", quantidade: null, suprimido: true, complementar: true },
    { chave: "parda", quantidade: null, suprimido: true, complementar: false },
  ],
  faixa_renda: [{ chave: "ate_meio_sm", quantidade: 60, suprimido: false }],
  urole: [
    { chave: "orient", quantidade: 3, suprimido: false },
    { chave: "estag_direito", quantidade: 2, suprimido: false },
  ],
};
const cargaOrientador = {
  itens: [{ id_usuario: 9, nome: "Olívia", ativos: 4, aguardando: 1, total: 5, disponivel: true }],
  sem_usuario: 2,
};
async function dashboardSetup(page, { urole = "prof", responder, indicadores, extra = {} } = {}) {
  const state = await setup(page, { user: { ...user, urole, ...extra } });
  const consultas = [];
  const pedidosIndicadores = [];
  await page.route("**/api/relatorio/indicadores/**", async (route) => {
    const url = new URL(route.request().url());
    const params = url.searchParams;
    const rota = url.pathname.split("/").pop();
    pedidosIndicadores.push({ rota, params });
    let data = indicadores?.(rota, params);
    if (!data && rota === "serie") data = serieDados;
    if (!data && rota === "carga") data = cargaOrientador;
    if (!data) {
      const itens = distribuicoesDados[params.get("dimensao")] ?? [];
      data = { itens, total: itens.reduce((t, i) => t + (i.quantidade ?? 0), 0) };
    }
    await route.fulfill({ json: { success: true, data } });
  });
  await page.route("**/api/relatorio/dashboard**", async (route) => {
    const params = new URL(route.request().url()).searchParams;
    consultas.push(params);
    const resposta = responder?.(params) ?? { data: dashboardDados };
    await route.fulfill(
      resposta.status
        ? { status: resposta.status, json: { success: false, error: { message: "Falha controlada" } } }
        : { json: { success: true, data: resposta.data } },
    );
  });
  return { ...state, consultas, pedidosIndicadores };
}
const cargaDashboard = (page) => page.getByRole("region", { name: "Carga por estagiário" });

test("dashboard: mostra carga, sem estagiário e tabela equivalente", async ({ page }) => {
  const { errors, consultas } = await dashboardSetup(page);
  await page.goto("/dashboard?aba=carga");
  const carga = cargaDashboard(page);
  await expect(carga.getByText("sem estagiário: 4")).toBeVisible();
  await expect(carga.locator("[role=img]")).toContainText("* Bruno");
  await expect(carga.getByText("* inativo ou sem vínculo com a unidade")).toBeVisible();
  await carga.getByText("Ver tabela").click();
  await expect(carga.getByRole("row", { name: /^Ana 10 3 13$/ })).toBeVisible();
  await expect(
    carga.getByRole("row", { name: /^Bruno \(inativo ou sem vínculo\) 5 1 6$/ }),
  ).toBeVisible();
  await expect(carga.getByRole("row", { name: /^Caio 0 0 0$/ })).toBeVisible();
  await expect(page.locator("[role=img] svg")).toHaveCount(1);
  await expect(page.getByRole("link", { name: "Dashboard" }).first()).toBeVisible();
  expect(consultas[0].get("data_inicio")).toMatch(/^\d{4}-01-01$/);
  expect(errors).toEqual([]);
});

test("dashboard: filtro de estagiário atualiza URL, requisição, gráfico e tabela", async ({ page }) => {
  const { consultas, errors } = await dashboardSetup(page, {
    responder: (p) => ({
      data: p.get("estagiario")
        ? { ...dashboardDados, carga: [dashboardDados.carga[0]], sem_estagiario: null }
        : dashboardDados,
    }),
  });
  await page.goto("/dashboard?aba=carga");
  const carga = cargaDashboard(page);
  await carga.getByText("Ver tabela").click();
  await expect(carga.locator("[role=img]")).toContainText("Bruno");
  await page.getByLabel("Estagiário", { exact: true }).click();
  await page.getByRole("option", { name: "Ana" }).click();
  await expect(page).toHaveURL(/estagiario=2/);
  await expect(carga.getByRole("row", { name: /Bruno/ })).toHaveCount(0);
  await expect(carga.getByRole("row", { name: /^Ana 10 3 13$/ })).toBeVisible();
  await expect(carga.locator("[role=img]")).not.toContainText("Bruno");
  await expect(carga.getByText(/sem estagiário:/)).toHaveCount(0);
  expect(consultas.at(-1).get("estagiario")).toBe("2");
  expect(errors).toEqual([]);
});

for (const origem of ["gráfico", "tabela"])
  test(`dashboard: clicar no nome do estagiário (${origem}) abre os casos dele`, async ({ page }) => {
    const { errors } = await dashboardSetup(page);
    const consultas = [];
    await page.route(/\/api\/caso\/?\?/, async (route) => {
      const params = new URL(route.request().url()).searchParams;
      consultas.push(params);
      const items = [{ ...caso, estagiario: { id: 3, nome: "Bruno" } }];
      await route.fulfill({ json: { success: true, data: { items, total: 1, total_pages: 1, page: 1 } } });
    });
    await page.goto("/dashboard?aba=carga");
    const carga = cargaDashboard(page);
    if (origem === "gráfico") {
      // Segunda linha: confere que o índice clicado é o do nome, com o eixo invertido.
      await carga.locator("[role=img] text", { hasText: "Bruno" }).click();
    } else {
      await carga.getByText("Ver tabela").click();
      await carga.getByRole("link", { name: /^Bruno/ }).click();
    }
    await expect(page).toHaveURL(/\/casos\?estagiario=3&grupo=em_aberto$/);
    expect(consultas.at(-1).get("estagiario")).toBe("3");
    expect(consultas.at(-1).get("grupo")).toBe("em_aberto");
    await expect(page.getByTestId("abas-casos").getByRole("link", { name: "Em aberto" })).toHaveAttribute("aria-current", "page");
    await expect(page.getByLabel("Deferimento")).toHaveText("Todas as situações");
    await page.getByRole("button", { name: "Limpar filtro de estagiário" }).click();
    await expect(page).not.toHaveURL(/estagiario=/);
    expect(errors).toEqual([]);
  });

test("dashboard: filtro de área avisa que a carga é parcial", async ({ page }) => {
  const { consultas } = await dashboardSetup(page);
  await page.goto("/dashboard?aba=carga");
  await expect(cargaDashboard(page)).toBeVisible();
  await expect(page.getByText(/carga parcial/i)).toHaveCount(0);
  await page.getByLabel("Área do Direito", { exact: true }).click();
  await page.getByRole("option", { name: "Penal" }).click();
  await expect(page.getByText(/carga parcial/i)).toBeVisible();
  expect(consultas.at(-1).get("areas")).toBe("penal");
});

test("dashboard: período invertido avisa e não consulta", async ({ page }) => {
  const { consultas } = await dashboardSetup(page);
  await page.goto("/dashboard?aba=carga&data_inicio=2026-01-01&data_final=2026-06-30");
  await expect(cargaDashboard(page)).toBeVisible();
  await page.getByLabel("Data Inicial").fill("2026-12-01");
  await page.getByLabel("Data Inicial").blur();
  await expect(page.getByText(/data final deve ser maior/i)).toBeVisible();
  expect(consultas).toHaveLength(1);
});

test("dashboard: sem dados mostra vazio", async ({ page }) => {
  const { errors } = await dashboardSetup(page, {
    indicadores: (rota) =>
      rota === "serie"
        ? { itens: [{ periodo: "2026-01", quantidade: 0, suprimido: false }], total: 0 }
        : rota === "distribuicao"
          ? { itens: [], total: 0 }
          : null,
    responder: () => ({
      data: {
        totais: { casos: 0, orientacoes: 0, usuarios_ativos: 0 },
        carga: [],
        sem_estagiario: 0,
        casos_por_area: [],
        orientacoes_por_area: [],
        opcoes: { orientadores: [], estagiarios: [] },
      },
    }),
  });
  await page.goto("/dashboard");
  // Duas séries e quatro distribuições.
  await expect(page.getByText("Nenhum registro no período.")).toHaveCount(6);
  await expect(page.locator("[role=img] svg")).toHaveCount(0);
  await page.getByRole("button", { name: "Carga" }).click();
  await expect(page.getByText("Nenhum estagiário encontrado.")).toBeVisible();
  await expect(page.locator("[role=img] svg")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("dashboard: erro da API mostra a tela de erro", async ({ page }) => {
  await dashboardSetup(page, { responder: () => ({ status: 500 }) });
  await page.goto("/dashboard");
  await expect(page.getByText("Erro do servidor")).toBeVisible();
});

test("dashboard: papel sem acesso não vê menu e recebe 403", async ({ page }) => {
  const { consultas } = await dashboardSetup(page, { urole: "estag_direito" });
  await page.goto("/");
  await expect(page.getByRole("link", { name: "Notificações" }).first()).toBeVisible();
  await expect(page.getByRole("link", { name: "Dashboard" })).toHaveCount(0);
  await page.goto("/dashboard");
  await expect(page.getByText("Acesso negado").first()).toBeVisible();
  expect(consultas).toHaveLength(0);
});

test("dashboard: troca de unidade não mostra números antigos com o nome novo", async ({ page }) => {
  const duas = [...unidades, { id: 2, nome: "Nova Lima", sigla: "NL", ativa: true }];
  await setup(page, { user: { ...user, urole: "prof", unidades: duas } });
  await page.route("**/api/relatorio/dashboard**", async (route) => {
    const nl = route.request().headers()["x-unidade-id"] === "2";
    if (nl) await new Promise((r) => setTimeout(r, 2000));
    await route.fulfill({
      json: { success: true, data: { ...dashboardDados, sem_estagiario: nl ? 99 : 4 } },
    });
  });
  await page.goto("/dashboard?aba=carga");
  await expect(page.getByText("Unidade: Belo Horizonte")).toBeVisible();
  await page.getByLabel("Unidade ativa").click();
  await page.getByRole("option", { name: "Nova Lima" }).click();
  await expect(page.getByText("Atualizando...")).toBeVisible({ timeout: 1500 });
  await expect(page.getByText("Unidade: Nova Lima")).toHaveCount(0);
  await expect(page.getByText("sem estagiário: 99")).toBeVisible();
  await expect(page.getByText("Unidade: Nova Lima")).toBeVisible();
});

test("dashboard: digitar a data consulta uma vez e não avisa no meio", async ({ page }) => {
  const { consultas } = await dashboardSetup(page);
  await page.goto("/dashboard?aba=carga&data_inicio=2024-01-01&data_final=2026-06-30");
  await expect(cargaDashboard(page)).toBeVisible();
  await page.getByLabel("Data Final").focus();
  // Dia e mês iguais: a ordem dos campos depende do idioma do navegador.
  await page.keyboard.type("02022025", { delay: 120 });
  await expect(page).toHaveURL(/data_final=2025-02-02/);
  await page.waitForTimeout(800);
  expect(consultas).toHaveLength(2);
  await expect(page.getByText(/data final deve ser maior/i)).toHaveCount(0);
});

test("dashboard: segundo filtro durante o carregamento preserva o primeiro", async ({ page }) => {
  const { consultas } = await dashboardSetup(page);
  await page.route("**/api/relatorio/dashboard**", async (route) => {
    if (route.request().url().includes("areas=penal"))
      await new Promise((r) => setTimeout(r, 2500));
    await route.fallback();
  });
  await page.goto("/dashboard");
  await page.getByLabel("Área do Direito", { exact: true }).click();
  await page.getByRole("option", { name: "Penal" }).click();
  await page.getByLabel("Estagiário", { exact: true }).click();
  await page.getByRole("option", { name: "Ana" }).click();
  await expect(page).toHaveURL(/areas=penal.*estagiario=2/, { timeout: 8000 });
  expect(consultas.at(-1).get("areas")).toBe("penal");
  expect(consultas.at(-1).get("estagiario")).toBe("2");
});

test("dashboard: data recém-digitada não se perde ao escolher outro filtro", async ({ page }) => {
  await dashboardSetup(page);
  await page.goto("/dashboard?data_inicio=2026-01-01&data_final=2026-06-30");
  await page.getByLabel("Data Inicial").fill("2026-03-01");
  await page.getByLabel("Estagiário", { exact: true }).click();
  await page.getByRole("option", { name: "Ana" }).click();
  await expect(page).toHaveURL(/estagiario=2/);
  await page.waitForTimeout(900);
  await expect(page).toHaveURL(/data_inicio=2026-03-01.*estagiario=2/);
});

test("dashboard: sair logo após mudar a data não volta para o dashboard", async ({ page }) => {
  await dashboardSetup(page);
  await page.goto("/dashboard?data_inicio=2026-01-01&data_final=2026-06-30");
  await page.getByLabel("Data Inicial").fill("2026-03-01");
  await page.getByRole("link", { name: "Sobre" }).click();
  await expect(page).toHaveURL(/\/sobre$/);
  await page.waitForTimeout(900);
  await expect(page).toHaveURL(/\/sobre$/);
});

const regiao = (page, nome) => page.getByRole("region", { name: nome });

test("dashboard: aba atendimento mostra totais, séries e distribuições", async ({ page }) => {
  const { errors, pedidosIndicadores } = await dashboardSetup(page);
  await page.goto("/dashboard");
  await expect(page.getByRole("button", { name: "Atendimento" })).toHaveAttribute("aria-current", "page");
  await expect(page.getByText("Pessoas atendidas no período")).toBeVisible();
  const porMes = regiao(page, "Casos por mês");
  await expect(porMes.locator("[role=img] svg")).toHaveCount(1);
  await porMes.getByText("Ver tabela").click();
  await expect(porMes.getByRole("row", { name: /^01\/2026 7$/ })).toBeVisible();
  const autor = regiao(page, "Orientações por quem registrou");
  await expect(autor.getByText("8 orientações; maior: Olívia, 6.")).toBeVisible();
  await expect(autor.locator("[role=img]")).toContainText("Autor desconhecido");
  await autor.getByText("Ver tabela").click();
  await expect(autor.getByRole("row", { name: /^Autor desconhecido 2$/ })).toBeVisible();
  await expect(regiao(page, "Casos por situação").locator("[role=img]")).toContainText("Outra");
  const metricas = pedidosIndicadores.filter((p) => p.rota === "serie").map((p) => p.params.get("metrica"));
  expect(metricas.sort()).toEqual(["atendidos", "casos", "orientacoes"]);
  expect(errors).toEqual([]);
});

test("dashboard: filtro de pessoa não vai para as orientações", async ({ page }) => {
  const { pedidosIndicadores } = await dashboardSetup(page);
  await page.goto("/dashboard?estagiario=2");
  await expect(page.getByText(/o filtro de pessoa não se aplica a elas/)).toBeVisible();
  const series = Object.fromEntries(
    pedidosIndicadores.filter((p) => p.rota === "serie").map((p) => [p.params.get("metrica"), p.params]),
  );
  expect(series.casos.get("estagiario")).toBe("2");
  expect(series.atendidos.get("estagiario")).toBe("2");
  expect(series.orientacoes.has("estagiario")).toBe(false);
});

test("dashboard: troca de aba e de papel atualiza URL, requisição e tabela", async ({ page }) => {
  const { errors, pedidosIndicadores } = await dashboardSetup(page);
  await page.goto("/dashboard");
  await page.getByRole("button", { name: "Carga" }).click();
  await expect(page).toHaveURL(/aba=carga/);
  await expect(cargaDashboard(page)).toBeVisible();
  await page.getByLabel("Papel no caso").click();
  await page.getByRole("option", { name: "Orientador" }).click();
  await expect(page).toHaveURL(/papel=orientador/);
  const carga = regiao(page, "Carga por orientador");
  await expect(carga.getByText("sem orientador: 2")).toBeVisible();
  await carga.getByText("Ver tabela").click();
  await expect(carga.getByRole("row", { name: /^Olívia 4 1 5$/ })).toBeVisible();
  expect(pedidosIndicadores.at(-1).params.get("papel")).toBe("orientador");

  await page.getByRole("button", { name: "Equipe" }).click();
  await expect(page).toHaveURL(/aba=equipe/);
  const equipe = regiao(page, "Equipe ativa por papel");
  await equipe.getByText("Ver tabela").click();
  await expect(equipe.getByRole("row", { name: /^Orientador 3$/ })).toBeVisible();
  expect(pedidosIndicadores.at(-1).params.get("metrica")).toBe("usuarios");
  expect(pedidosIndicadores.at(-1).params.get("dimensao")).toBe("urole");
  expect(errors).toEqual([]);
});

test("dashboard: perfil mostra < 5 no gráfico e na tabela e filtra por sexo", async ({ page }) => {
  const { errors, pedidosIndicadores } = await dashboardSetup(page);
  await page.goto("/dashboard?aba=perfil");
  const sexo = regiao(page, "Pessoas por sexo");
  await expect(sexo.locator("[role=img]")).toContainText("< 5");
  await expect(sexo.getByText("120 pessoas; maior: Feminino, 120.")).toBeVisible();
  await sexo.getByText("Ver tabela").click();
  await expect(sexo.getByRole("row", { name: /^Feminino 120$/ })).toBeVisible();
  await expect(sexo.getByRole("row", { name: /^Masculino < 5$/ })).toBeVisible();
  // A complementar não é "< 5": pode valer 5 ou mais.
  const raca = regiao(page, "Pessoas por raça/cor");
  await expect(raca.locator("[role=img]")).toContainText("oculto");
  await raca.getByText("Ver tabela").click();
  await expect(raca.getByRole("row", { name: /^Branca oculto$/ })).toBeVisible();
  await expect(raca.getByRole("row", { name: /^Parda < 5$/ })).toBeVisible();
  const dimensoes = pedidosIndicadores.map((p) => p.params.get("dimensao"));
  expect(dimensoes).toEqual(expect.arrayContaining(["sexo", "raca", "faixa_renda"]));

  await page.getByLabel("Sexo", { exact: true }).click();
  await page.getByRole("option", { name: "Feminino" }).click();
  await expect(page).toHaveURL(/sexo=F/);
  await expect(page.getByText(/Filtro de perfil: conta casos/)).toBeVisible();
  expect(pedidosIndicadores.at(-1).params.get("sexo")).toBe("F");

  await page.getByLabel("Contar pessoas de").click();
  await page.getByRole("option", { name: "Orientações" }).click();
  await expect(page).toHaveURL(/metrica=orientacoes/);
  await expect(page.getByText(/"Sem ficha" domina/)).toBeVisible();
  expect(pedidosIndicadores.at(-1).params.get("metrica")).toBe("orientacoes");
  expect(errors).toEqual([]);
});

test("dashboard: subárea aparece só para área com subárea", async ({ page }) => {
  const { pedidosIndicadores } = await dashboardSetup(page);
  await page.goto("/dashboard");
  await expect(page.getByLabel("Subárea", { exact: true })).toHaveCount(0);
  await page.getByLabel("Área do Direito", { exact: true }).click();
  await page.getByRole("option", { name: "Cível" }).click();
  await page.getByLabel("Subárea", { exact: true }).click();
  await page.getByRole("option", { name: "Família" }).click();
  await expect(page).toHaveURL(/areas=civel.*sub_areas=familia|sub_areas=familia.*areas=civel/);
  await expect(regiao(page, "Casos por subárea")).toBeVisible();
  expect(pedidosIndicadores.at(-1).params.get("sub_areas")).toBe("familia");
  await page.getByLabel("Área do Direito", { exact: true }).click();
  await page.getByRole("option", { name: "Penal" }).click();
  await expect(page).not.toHaveURL(/sub_areas/);
  await expect(page.getByLabel("Subárea", { exact: true })).toHaveCount(0);
});

test("dashboard: todas as unidades compara as unidades", async ({ page }) => {
  const duas = [...unidades, { id: 2, nome: "Nova Lima", sigla: "NL", ativa: true }];
  const { pedidosIndicadores } = await dashboardSetup(page, {
    extra: { unidades: duas },
    indicadores: (rota, p) =>
      p.get("dimensao") === "unidade"
        ? {
            itens: [
              { chave: "1", rotulo: "Belo Horizonte", quantidade: 8, suprimido: false },
              { chave: "2", rotulo: "Nova Lima", quantidade: 4, suprimido: false },
            ],
            total: 12,
          }
        : null,
  });
  await page.addInitScript(() => localStorage.setItem("unidade_ativa", "todas"));
  await page.goto("/dashboard");
  await expect(page.getByText("Todas as unidades", { exact: true }).first()).toBeVisible();
  const porUnidade = regiao(page, "Casos por unidade");
  await expect(porUnidade.locator("[role=img]")).toContainText("Nova Lima");
  expect(pedidosIndicadores.some((p) => p.params.get("dimensao") === "unidade")).toBe(true);
});

// --- "Todas as unidades": só consulta ---------------------------------------
const duasUnidades = [...unidades, { id: 2, nome: "Nova Lima", sigla: "NL", ativa: true }];
const AVISO_TODAS = /"Todas as unidades" é só para consulta/;

async function setupTodas(page, overrides = {}) {
  const contexto = await setup(page, { user: { ...user, unidades: duasUnidades }, ...overrides });
  // Depois do init script do setup, que guarda a unidade 1.
  await page.addInitScript(() => localStorage.setItem("unidade_ativa", "todas"));
  return contexto;
}

// Detalhe do caso: seções em abas (?aba=); a ativa leva aria-current="page".
async function abrirAbaCaso(page, nome) {
  const nav = page.getByRole("navigation", { name: "Seções do caso" });
  const link = nav.getByRole("link", { name: new RegExp(`^${nome}\\b`) });
  await link.click();
  await expect(link).toHaveAttribute("aria-current", "page");
}

async function escolherUnidade(page, nome) {
  await page.getByLabel("Unidade ativa").click();
  await page.getByRole("option", { name: nome }).click();
}

test("todas: detalhe do caso desativa e explica os controles de gravação", async ({ page }) => {
  const { errors } = await setupTodas(page, {
    caso: {
      ...caso,
      processos: [{ id: 5, especie: "Ação", numero: null, status: true, id_caso: 21 }],
      arquivos: [{ id: 7, link_arquivo: "abc_peticao.pdf", id_caso: 21 }],
    },
  });
  await page.route("**/api/caso/21/lembretes", (r) =>
    r.fulfill({ json: { success: true, data: [{ id: 3, num_lembrete: 1, descricao: "Ligar", data_lembrete: "2026-12-10", status: true }] } }),
  );
  await page.goto("/casos/21");
  await expect(page.getByRole("heading", { name: "Caso #21" })).toBeVisible();
  await expect(page.getByTestId("aviso-so-consulta")).toHaveText(AVISO_TODAS);

  const editar = page.getByRole("link", { name: "Editar" });
  await expect(editar).toHaveAttribute("aria-disabled", "true");
  await expect(editar).not.toHaveAttribute("href");
  await expect(editar).toHaveAttribute("title", AVISO_TODAS);
  // Cada seção fica numa aba: percorre todas, somando os controles bloqueados.
  // Editar/inativar processo, editar/excluir lembrete, Nova pasta. No navegador de arquivos,
  // substituir, renomear e excluir somem do menu do arquivo (conferido abaixo).
  const bloqueados = { Processos: 0, Arquivos: 0, Lembretes: 0, Eventos: 0 };
  for (const [secao, nome] of [["Processos", "Novo Processo"], ["Arquivos", "Enviar"], ["Lembretes", "Novo Lembrete"], ["Eventos", "Novo Evento"]]) {
    await abrirAbaCaso(page, secao);
    const botao = page.getByRole("button", { name: nome });
    await expect(botao, nome).toBeDisabled();
    await expect(botao, nome).toHaveAttribute("title", AVISO_TODAS);
    bloqueados[secao] = await page.locator(`main button[title*="só para consulta"]`).count();
    // Consultar continua liberado.
    if (secao === "Arquivos") {
      const novaPasta = page.getByRole("button", { name: "Nova pasta" });
      await expect(novaPasta).toBeDisabled();
      await expect(novaPasta).toHaveAttribute("title", AVISO_TODAS);
      await page.getByRole("button", { name: "Ações de abc_peticao.pdf" }).click();
      await expect(page.getByRole("menuitem", { name: "Baixar" })).toBeEnabled();
      for (const gravacao of ["Renomear", "Substituir", "Excluir"])
        await expect(page.getByRole("menuitem", { name: gravacao })).toHaveCount(0);
      await page.keyboard.press("Escape");
    }
  }
  expect(Object.values(bloqueados).reduce((a, b) => a + b, 0)).toBe(9);
  // O motivo aparece ao passar o mouse, e o clique não faz nada.
  await expect(editar).toHaveCSS("pointer-events", "auto");
  await expect(page.getByRole("button", { name: "Novo Evento" })).toHaveCSS("pointer-events", "auto");
  await editar.click({ force: true });
  await page.getByRole("button", { name: "Novo Evento" }).click({ force: true });
  await expect(page).toHaveURL(/\/casos\/21\?aba=eventos$/);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Voltar" })).toHaveAttribute("href", "/casos");

  // Sair de "todas" numa tela de detalhe leva à lista, como toda troca de unidade.
  await escolherUnidade(page, "Belo Horizonte");
  await expect(page).toHaveURL(/\/casos$/);
  await expect(page.getByTestId("aviso-so-consulta")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Novo Caso" })).toHaveAttribute("href", "/casos/cadastrar-novo-caso");
  // Reaberto com a unidade escolhida, o caso volta a aceitar gravação.
  await page.goBack();
  await expect(page.getByRole("link", { name: "Editar" })).toHaveAttribute("href", "/casos/21/editar?aba=eventos");
  await expect(page.getByRole("button", { name: "Novo Evento" })).toBeEnabled();
  for (const secao of ["Eventos", "Processos", "Arquivos", "Lembretes", "Histórico", "Auditoria", "Caso"]) {
    await abrirAbaCaso(page, secao);
    await expect(page.locator(`main [title*="só para consulta"]`), secao).toHaveCount(0);
  }
  await expect(page.getByRole("link", { name: "Editar" })).toHaveAttribute("href", "/casos/21/editar");
  expect(errors).toEqual([]);
});

test("todas: lista de casos desativa Novo Caso, Editar e Desativar", async ({ page }) => {
  await setupTodas(page);
  await page.route(/\/api\/caso\/?\?/, (r) =>
    r.fulfill({ json: { success: true, data: { items: [caso], total: 1, page: 1, per_page: 20, total_pages: 1 } } }),
  );
  await page.goto("/casos");
  const linha = page.getByRole("row").filter({ hasText: "Cível" }).last();
  await expect(linha).toBeVisible();
  await expect(page.getByRole("link", { name: "Novo Caso" })).toHaveAttribute("aria-disabled", "true");
  await expect(linha.locator(`[title*="só para consulta"]`)).toHaveCount(2);
  await expect(linha.getByTitle("Visualizar")).toHaveAttribute("href", "/casos/21");
  await linha.locator(`button[title*="só para consulta"]`).click({ force: true });
  await expect(page.getByRole("alertdialog")).toHaveCount(0);
  // Usuários não é dado de unidade: segue ativo.
  await page.goto("/usuarios");
  await expect(page.getByRole("link", { name: "Novo Usuário" })).toHaveAttribute("href", "/usuarios/novo-usuario");
});

test("todas: tela de edição leva ao aviso e volta, com a query, ao escolher a unidade", async ({ page }) => {
  const { errors } = await setupTodas(page);
  const pedidos = [];
  page.on("request", (r) => {
    if (r.url().includes("/api/caso/21")) pedidos.push(r.headers()["x-unidade-id"]);
  });
  await page.goto("/casos");
  await page.goto("/casos/21/editar?origem=lista&x=1");
  await expect(page).toHaveURL(/\/escolher-unidade\?de=%2Fcasos%2F21%2Feditar%3Forigem%3Dlista%26x%3D1$/);
  await expect(page.getByText("Escolha uma unidade", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Unidade ativa")).toBeVisible();
  pedidos.length = 0;

  await escolherUnidade(page, "Nova Lima");
  await expect(page).toHaveURL(/\/casos\/21\/editar\?origem=lista&x=1$/);
  await expect(page.locator('[name="descricao"]')).toHaveText("Descrição original");
  expect(new Set(pedidos)).toEqual(new Set(["2"]));
  // O aviso não fica no histórico: voltar não devolve o usuário a ele.
  await page.goBack();
  await expect(page).toHaveURL(/\/casos$/);
  expect(errors).toEqual([]);
});

for (const de of ["//evil.example/x", "/\\evil.example/x", "/\t/evil.example/x", "https://evil.example/x", "javascript:alert(1)", "http://["]) {
  test(`escolher-unidade: retorno ${JSON.stringify(de)} não sai do sistema`, async ({ page }) => {
    const { errors } = await setup(page);
    await page.goto(`/escolher-unidade?de=${encodeURIComponent(de)}`);
    await expect(page).toHaveURL("http://127.0.0.1:5302/");
    expect(errors).toEqual([]);
  });
}

test("todas guardado para quem só tem uma unidade: volta para a unidade dele", async ({ page }) => {
  await setup(page);
  await page.addInitScript(() => localStorage.setItem("unidade_ativa", "todas"));
  await page.goto("/");
  const atalho = page.getByRole("main").getByRole("link", { name: "Casos", exact: true });
  await expect(atalho).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem("unidade_ativa"))).toBe("1");
  await expect(page.getByTestId("aviso-so-consulta")).toHaveCount(0);
  // Com o store já conciliado, a navegação seguinte manda a unidade certa.
  const pedido = page.waitForRequest((r) => /\/api\/caso\/?\?/.test(r.url()));
  await atalho.click();
  expect((await pedido).headers()["x-unidade-id"]).toBe("1");
});

test("todas guardado e a segunda unidade perdida: a tela abre na unidade que restou", async ({ page }) => {
  const { errors } = await setup(page);
  // Só na primeira carga, como o valor que ficou guardado de outra sessão.
  await page.addInitScript(() => {
    if (sessionStorage.getItem("semeado")) return;
    sessionStorage.setItem("semeado", "1");
    localStorage.setItem("unidade_ativa", "todas");
  });
  // Como a API: "todas" com uma unidade só responde 403.
  await page.route(/\/api\/(caso|user\/opcoes)/, async (route) => {
    if (route.request().headers()["x-unidade-id"] !== "todas") return route.fallback();
    await route.fulfill({
      status: 403,
      json: { success: false, error: { message: "Você não tem acesso a mais de uma unidade" } },
    });
  });
  await page.goto("/casos");
  await expect(page.getByRole("heading", { name: "Casos", level: 1 })).toBeVisible();
  await expect(page.getByText("Você não tem acesso a mais de uma unidade")).toHaveCount(0);
  expect(await page.evaluate(() => localStorage.getItem("unidade_ativa"))).toBe("1");
  expect(errors).toEqual([]);
});

// Regressões da etapa 1 do ensaio independente do PR #462.
test('etapa 1: lote bloqueia duplo envio e preserva justificativa no erro', async ({ page }) => {
  const { errors } = await setup(page);
  await page.route(/\/api\/caso\/?\?/, r => r.fulfill({ json: { success: true, data: { items: [caso], total: 1, page: 1, per_page: 20 } } }));
  const pedidos = [];
  let responder;
  await page.route('**/api/caso/indeferir-lote', async route => {
    pedidos.push(route.request().postDataJSON());
    await new Promise(resolve => { responder = resolve; });
    await route.fulfill(pedidos.length === 1
      ? { status: 400, json: { success: false, error: { message: 'Falha controlada no lote' } } }
      : { json: { success: true, data: { total: 1 } } });
  });
  await page.goto('/casos');
  await page.getByRole('checkbox', { name: 'Selecionar caso 21' }).check();
  await page.getByRole('button', { name: 'Indeferir selecionados' }).click();
  const dialog = page.getByRole('alertdialog');
  const confirmar = dialog.getByRole('button', { name: 'Indeferir', exact: true });
  await dialog.getByLabel('Justificativa').fill('Justificativa preservada');
  await confirmar.dblclick({ delay: 50 });
  await expect.poll(() => pedidos.length).toBe(1);
  await expect(confirmar).toBeDisabled();
  await expect(dialog.getByRole('button', { name: 'Cancelar' })).toBeDisabled();
  responder();
  await expect(confirmar).toBeEnabled();
  await expect(dialog.getByLabel('Justificativa')).toHaveValue('Justificativa preservada');
  await expect(page.getByText('Falha controlada no lote', { exact: true })).toBeVisible();
  await confirmar.click();
  await expect.poll(() => pedidos.length).toBe(2);
  responder();
  await expect(dialog).toHaveCount(0);
  expect(pedidos).toEqual(Array(2).fill({ ids: [21], justif_indeferimento: 'Justificativa preservada' }));
  expect(errors).toEqual([]);
});

test('etapa 1: CPF duplicado preserva cadastro novo e permite corrigir somente CPF', async ({ page }) => {
  await setup(page);
  const pedidos = [];
  await page.route(/\/api\/atendido\/?$/, async route => {
    if (route.request().method() !== 'POST') return route.fallback();
    const body = route.request().postDataJSON(); pedidos.push(body);
    await route.fulfill(pedidos.length === 1
      ? { status: 400, json: { success: false, error: { message: 'CPF duplicado', details: { existente_id: 11, field: 'cpf' } } } }
      : { status: 201, json: { success: true, data: { ...atendido, ...body, id: 11 } } });
  });
  await page.goto('/plantao/atendidos-assistidos/novo-atendido');
  for (const [name, value] of Object.entries({ nome: 'Pessoa nova', cpf: atendido.cpf, email: 'nova@example.test', celular: '31988881234', cep: '30130110', numero: '22' })) await page.locator(`[name=${name}]`).fill(value);
  await page.getByLabel('Data de Nascimento', { exact: true }).click();
  await page.locator('[data-calendar-day]:not([data-disabled])').first().click();
  await page.keyboard.press('Escape');
  await page.getByRole('combobox', { name: 'Estado Civil', exact: true }).click();
  await page.getByRole('option', { name: 'Solteiro', exact: true }).click();
  const como = await page.locator('label').filter({ hasText: /Como conheceu/ }).getAttribute('for');
  await page.locator(`[id="${como}"]`).click();
  await page.getByRole('option', { name: 'Assistidos/ex-assistidos', exact: true }).click();
  // As duas perguntas começam sem resposta (reteste do PR #512).
  for (const pergunta of ['Procurou outro local?', 'PJ Constituída?']) {
    await expect(page.getByRole('option')).toHaveCount(0);
    await page.getByRole('combobox', { name: pergunta, exact: true }).click();
    await page.getByRole('option', { name: 'Não', exact: true }).click();
  }
  await expect(page.locator('[name=logradouro]')).toHaveValue(endereco.logradouro);
  const before = await page.locator('form input').evaluateAll(inputs => Object.fromEntries(inputs.map(i => [i.name, i.value])));
  await page.getByRole('button', { name: 'Criar Atendido', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Abrir cadastro' })).toBeVisible();
  for (const name of ['nome', 'cpf', 'email', 'celular', 'cep', 'numero', 'data_nascimento', 'logradouro', 'bairro', 'cidade', 'estado']) await expect(page.locator(`[name=${name}]`)).toHaveValue(before[name]);
  const pop = page.waitForEvent('popup');
  await page.getByRole('button', { name: 'Abrir cadastro' }).click();
  const popup = await pop;
  await expect(popup).toHaveURL(/\/atendidos-assistidos\/11$/);
  await popup.close();
  await page.locator('[name=cpf]').fill('11144477735');
  await page.getByRole('button', { name: 'Criar Atendido', exact: true }).click();
  await expect.poll(() => pedidos.length).toBe(2);
  expect({ ...pedidos[1], cpf: pedidos[0].cpf }).toEqual(pedidos[0]);
  await expect(page).toHaveURL(/\/atendidos-assistidos\/11$/);
});

for (const cnpj of ['12', '', null]) test(`etapa 1: PJ preserva CNPJ legado ${JSON.stringify(cnpj)} nos dois formulários`, async ({ page }) => {
  const assistido = { sexo: 'M', profissao: 'Estudante', raca: 'parda', rg: '123456', grau_instrucao: 'superior_comp', salario: 0, beneficio: 'nao', contribui_inss: 'nao', qtd_pessoas_moradia: 1, renda_familiar: 0, participacao_renda: 'principal', tipo_moradia: 'propria_quitada', possui_outros_imoveis: false, possui_veiculos: false, doenca_grave_familia: 'nao', assistido_pessoa_juridica: { enquadramento: 'mei', socios: [], situacao_receita: 'Ativa' } };
  const { db, writes, errors } = await setup(page, { atendido: { ...atendido, cnpj, pj_constituida: 'sim', repres_legal: true, assistido } });
  await page.route('**/api/atendido/11/assistido', async route => {
    const body = route.request().postDataJSON(); writes.push({ path: '/api/atendido/11/assistido', body }); db.atendido.assistido = { ...db.atendido.assistido, ...body };
    await route.fulfill({ json: { success: true, data: db.atendido } });
  });
  const edit = '/plantao/atendidos-assistidos/11/editar';
  await page.goto(edit);
  await expect(page.getByRole('heading', { name: 'Editar Assistido' })).toBeVisible();
  await page.locator('[name=celular]').fill('31988881234');
  await page.getByRole('button', { name: 'Salvar Alterações', exact: true }).first().click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body).not.toHaveProperty('cnpj');
  expect(db.atendido.cnpj).toBe(cnpj);
  await page.goto(edit);
  await page.locator('form').nth(1).locator('[name=profissao]').fill('Profissão revisada');
  await page.getByRole('button', { name: 'Salvar Alterações', exact: true }).last().click();
  await expect.poll(() => writes.length).toBe(2);
  expect(writes[1].body).not.toHaveProperty('cnpj');
  expect(db.atendido.cnpj).toBe(cnpj);
  await page.goto(edit);
  await page.locator('[name=cnpj]').fill('123');
  await page.getByRole('button', { name: 'Salvar Alterações', exact: true }).first().click();
  await expect(page.locator('[name=cnpj]')).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByText('CNPJ inválido', { exact: true })).toHaveCount(1);
  expect(writes).toHaveLength(2);
  await page.locator('[name=cnpj]').fill('12345678000195');
  await page.getByRole('button', { name: 'Salvar Alterações', exact: true }).first().click();
  await expect.poll(() => writes.length).toBe(3);
  expect(writes[2].body.cnpj.replace(/\D/g, '')).toBe('12345678000195');
  expect(errors).toEqual([]);
});

test('etapa 1: mensagens repetidas de validação não derrubam o formulário', async ({ page }) => {
  const { writes, errors } = await setup(page, { atendido: { ...atendido, email: 'email-invalido' } });
  await page.goto('/plantao/atendidos-assistidos/11/editar');
  await expect(page.getByRole('heading', { name: 'Editar Atendido' })).toBeVisible();
  await expect(page.getByText('Email inválido', { exact: true })).toHaveCount(1);
  await page.locator('[name=email]').fill('corrigido@example.test');
  await page.getByRole('button', { name: 'Salvar Alterações', exact: true }).click();
  await expect.poll(() => writes.length).toBe(1);
  expect(errors).toEqual([]);
});

test('etapa 1: mudar para PJ aceita CNPJ vazio e confere o CNPJ informado', async ({ page }) => {
  // CNPJ é opcional mesmo com PJ constituída (#176, #365); o informado é conferido.
  const { writes } = await setup(page, { atendido: { ...atendido, cnpj: '', repres_legal: true } });
  await page.goto('/plantao/atendidos-assistidos/11/editar');
  await page.getByRole('combobox', { name: 'PJ Constituída?', exact: true }).click();
  await page.getByRole('option', { name: 'Sim', exact: true }).click();
  await page.locator('[name=cnpj]').fill('123');
  await page.getByRole('button', { name: 'Salvar Alterações', exact: true }).click();
  await expect(page.locator('[name=cnpj]')).toHaveAttribute('aria-invalid', 'true');
  expect(writes).toHaveLength(0);
  await page.locator('[name=cnpj]').fill('');
  await page.getByRole('button', { name: 'Salvar Alterações', exact: true }).click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body.pj_constituida).toBe('sim');
});

// Etapa 2: seleção pertence à consulta atual, e calendários participam da validação.
test('etapa 2: seleção é descartada ao mudar página, filtro ou unidade', async ({ page }) => {
  const { errors } = await setup(page, { user: { ...user, unidades: duasUnidades } });
  await page.route('**/api/caso?**', route => {
    const q = new URL(route.request().url()).searchParams;
    const currentPage = Number(q.get('page') || 1);
    const id = currentPage === 1 ? 21 : 22;
    return route.fulfill({ json: { success: true, data: {
      items: [{ ...caso, id }], total: 21, page: currentPage, per_page: 20
    } } });
  });
  await page.goto('/casos');
  const primeiro = page.getByRole('checkbox', { name: 'Selecionar caso 21' });
  await primeiro.check();
  await expect(primeiro).toBeChecked();
  await page.getByRole('button', { name: 'Próxima página', exact: true }).click();
  await expect(page.getByRole('checkbox', { name: 'Selecionar caso 22' })).not.toBeChecked();
  await page.getByRole('button', { name: 'Página anterior', exact: true }).click();
  await expect(primeiro).not.toBeChecked();
  await primeiro.check();
  const busca = page.getByLabel('Descrição, parte envolvida ou estagiário', { exact: true });
  await busca.fill('mesmo caso ainda listado');
  await expect(page).toHaveURL(/search=mesmo/);
  await expect(primeiro).not.toBeChecked();
  await busca.fill('');
  await expect.poll(() => new URL(page.url()).searchParams.get('search') || '').toBe('');
  await expect(primeiro).not.toBeChecked();
  await primeiro.check();
  await escolherUnidade(page, 'Nova Lima');
  await expect.poll(() => page.evaluate(() => localStorage.getItem('unidade_ativa'))).toBe('2');
  await expect(primeiro).not.toBeChecked();
  await escolherUnidade(page, 'Belo Horizonte');
  await expect(primeiro).not.toBeChecked();
  await primeiro.check();
  await page.getByRole('button', { name: 'Marcar todos desta página', exact: true }).click();
  await expect(primeiro).toBeChecked();
  await page.getByRole('button', { name: 'Limpar', exact: true }).click();
  await expect(primeiro).not.toBeChecked();
  expect(errors).toEqual([]);
});

test('etapa 2: datas obrigatórias são nomeadas em um aviso e o calendário recebe foco', async ({ page }) => {
  const { writes, errors } = await setup(page, { user: { ...user, nascimento: '', data_entrada: '' } });
  await page.goto('/usuarios/1/editar');
  await page.getByRole('button', { name: 'Salvar Alterações', exact: true }).click();
  const aviso = page.locator('[data-sonner-toast]').filter({ hasText: 'Corrija os campos' });
  await expect(aviso).toHaveCount(1);
  await expect(aviso).toHaveText(/^\s*Corrija os campos: Data de Nascimento, Data de Entrada\s*$/);
  const nascimento = page.getByLabel('Data de Nascimento', { exact: true });
  const entrada = page.getByLabel('Data de Entrada', { exact: true });
  await expect(nascimento).toBeFocused();
  await expect(nascimento).toHaveAttribute('aria-invalid', 'true');
  await expect(entrada).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByText('Data de nascimento é obrigatória', { exact: true })).toBeVisible();
  await expect(page.getByText('Data de entrada é obrigatória', { exact: true })).toBeVisible();
  expect(writes).toHaveLength(0);
  for (const campo of [nascimento, entrada]) {
    await campo.click();
    await page.locator('[data-calendar-day]:not([data-disabled])').first().click();
    await page.keyboard.press('Escape');
  }
  await page.getByRole('button', { name: 'Salvar Alterações', exact: true }).click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body.nascimento).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  expect(writes[0].body.data_entrada).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  expect(errors).toEqual([]);
});

// #326: sessão vencida no meio do preenchimento não pode perder o texto.
async function sessaoQueVence(page, db, { repassarGravacoes = false } = {}) {
  const gravacoes = [];
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname.replace(/\/$/, "");
    if (path === "/api/auth/login") {
      db.vencida = false;
      return route.fulfill({
        json: { success: true, data: { token: "token-novo", user: db.user } },
      });
    }
    if (db.vencida)
      return route.fulfill({
        status: 401,
        json: { success: false, error: { message: "Token expirado" } },
      });
    if (repassarGravacoes) return route.fallback();
    if (req.method() === "POST" || req.method() === "PUT")
      gravacoes.push({ path, method: req.method(), body: req.postDataJSON() });
    if (req.method() === "POST")
      return route.fulfill({
        status: 201,
        json: { success: true, data: { ...req.postDataJSON(), id: 77 } },
      });
    return route.fallback();
  });
  return gravacoes;
}
const rascunhosGuardados = (page) =>
  page.evaluate(() =>
    Object.keys(localStorage).filter((k) => k.startsWith("gl:rascunho:")),
  );
async function vencerSessaoERelogar(
  page,
  db,
  url,
  enviar = () => page.locator("button[type=submit]").last().click(),
) {
  db.vencida = true;
  await page.context().clearCookies();
  await enviar();
  await expect(page).toHaveURL(
    `/login?redirectTo=${encodeURIComponent(url)}`,
  );
  await page.locator("[name=email]").fill("admin@example.test");
  await page.locator("[name=password]").fill("senha-teste");
  await page.getByRole("button", { name: "Entrar" }).click();
  await expect(page).toHaveURL(url);
  await expect(page.getByTestId("aviso-rascunho")).toBeVisible();
}

test("#326 orientação nova: 401 ao salvar leva ao login e volta com o texto", async ({
  page,
}) => {
  const { db } = await setup(page);
  const gravacoes = await sessaoQueVence(page, db);
  const url = "/plantao/orientacoes-juridicas/nova-orientacao-juridica";
  await page.goto(url);
  await expect(page.getByTestId("aviso-rascunho")).toHaveCount(0);
  await page.getByRole("combobox", { name: "Área do Direito" }).click();
  await page.getByRole("option", { name: "Penal" }).click();
  const texto = "Texto longo da orientação que não pode se perder no 401.";
  await page.locator("[name=descricao]").fill(texto);
  await vencerSessaoERelogar(page, db, url);
  expect(gravacoes).toEqual([]);
  await expect(page.locator("[name=descricao]")).toHaveText(texto);
  await page.locator("button[type=submit]").last().click();
  await expect.poll(() => gravacoes.length).toBe(1);
  expect(gravacoes[0].body).toMatchObject({
    descricao: `<p>${texto}</p>`,
    area_direito: "penal",
  });
  await expect(page).toHaveURL(/\/orientacoes-juridicas\/77$/);
  expect(await rascunhosGuardados(page)).toEqual([]);
});

test("#326 caso novo: 401 ao salvar leva ao login e volta com o texto", async ({
  page,
}) => {
  const { db } = await setup(page);
  const gravacoes = await sessaoQueVence(page, db);
  const url = "/casos/cadastrar-novo-caso";
  await page.goto(url);
  await page.getByRole("combobox", { name: "Área do Direito" }).click();
  await page.getByRole("option", { name: "Penal" }).click();
  const texto = "Relato do caso digitado antes de a sessão vencer.";
  await page.locator("[name=descricao]").fill(texto);
  await vencerSessaoERelogar(page, db, url);
  await expect(page.locator("[name=descricao]")).toHaveText(texto);
  await page.locator("button[type=submit]").last().click();
  await expect.poll(() => gravacoes.length).toBe(1);
  expect(gravacoes[0]).toMatchObject({
    path: "/api/caso",
    body: { descricao: `<p>${texto}</p>`, area_direito: "penal" },
  });
  await expect(page).toHaveURL(/\/casos\/77$/);
  expect(await rascunhosGuardados(page)).toEqual([]);
});

test("#326 atendido em edição: 401 ao salvar leva ao login e volta com o texto", async ({
  page,
}) => {
  const { db, writes } = await setup(page);
  await sessaoQueVence(page, db);
  const url = "/plantao/atendidos-assistidos/11/editar";
  await page.goto(url);
  await expect(page.locator("[name=nome]")).toHaveValue("Pessoa Teste");
  await page.locator("[name=nome]").fill("Nome corrigido antes do 401");
  await vencerSessaoERelogar(page, db, url);
  await expect(page.locator("[name=nome]")).toHaveValue(
    "Nome corrigido antes do 401",
  );
  await page.locator("button[type=submit]").first().click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body.nome).toBe("Nome corrigido antes do 401");
  await expect(page).not.toHaveURL(/\/editar$/);
  expect(await rascunhosGuardados(page)).toEqual([]);
});

for (const s of scenarios)
  test(`#326 ${s.name}: abrir sem alterar não cria rascunho`, async ({
    page,
  }) => {
    await setup(page);
    await page.goto(s.url);
    await expect(page.locator(`[name="${s.field}"]`).first()).toBeVisible();
    await page.waitForTimeout(500);
    expect(await rascunhosGuardados(page)).toEqual([]);
    await page.reload();
    await expect(page.locator(`[name="${s.field}"]`).first()).toBeVisible();
    await expect(page.getByTestId("aviso-rascunho")).toHaveCount(0);
  });

test("#326 descartar rascunho volta ao registro salvo; cancelar apaga", async ({
  page,
}) => {
  await setup(page);
  const url = "/plantao/orientacoes-juridicas/41/editar";
  await page.goto(url);
  const campo = page.locator("[name=descricao]");
  await expect(campo).toHaveText("Orientação original");
  await campo.fill("Texto que vai ser descartado");
  await page.reload();
  await expect(campo).toHaveText("Texto que vai ser descartado");
  await page.getByRole("button", { name: "Descartar rascunho" }).click();
  await expect(campo).toHaveText("Orientação original");
  await expect(page.getByTestId("aviso-rascunho")).toHaveCount(0);
  expect(await rascunhosGuardados(page)).toEqual([]);
  await campo.fill("Texto abandonado no cancelar");
  await expect.poll(() => rascunhosGuardados(page)).toHaveLength(1);
  await page.getByRole("link", { name: "Cancelar" }).click();
  // Aberto direto (sem tela anterior): Cancelar cai no detalhe da orientação.
  await expect(page).toHaveURL("/plantao/orientacoes-juridicas/41");
  expect(await rascunhosGuardados(page)).toEqual([]);
});

test("#326 sair apaga os rascunhos do usuário e preserva os de outros", async ({
  page,
}) => {
  await setup(page);
  await page.goto("/plantao/orientacoes-juridicas/41/editar");
  await page.locator("[name=descricao]").fill("Rascunho com dado pessoal");
  await expect.poll(() => rascunhosGuardados(page)).toHaveLength(1);
  await page.evaluate(() =>
    localStorage.setItem(
      "gl:rascunho:v1:OUTRO:1:/casos/cadastrar-novo-caso#caso:novo",
      JSON.stringify({ dados: { descricao: "x" }, salvoEm: Date.now() }),
    ),
  );
  await page.getByRole("button", { name: /Admin Teste/ }).last().click();
  await page.getByRole("menuitem", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login/);
  expect(await rascunhosGuardados(page)).toEqual([
    "gl:rascunho:v1:OUTRO:1:/casos/cadastrar-novo-caso#caso:novo",
  ]);
});

test("#326 rascunho: unidade do helper e destino do login", async ({ page }) => {
  await page.goto("/login");
  const { build } = require("../../web/node_modules/esbuild");
  const path = require("node:path");
  const bundle = await build({
    stdin: {
      contents:
        "export * from './src/lib/utils/rascunho.ts'; export { destinoInterno, loginVoltandoPara } from './src/lib/utils/rotas.ts';",
      resolveDir: path.resolve(__dirname, "../../web"),
    },
    bundle: true,
    write: false,
    format: "iife",
    globalName: "RascunhoTeste",
  });
  await page.addScriptTag({ content: bundle.outputFiles[0].text });
  const r = await page.evaluate(() => {
    const R = window.RascunhoTeste;
    localStorage.clear();
    const ana = { tenant: "DAJ", usuario: 1 };
    const beto = { tenant: "DAJ", usuario: 2 };
    const anaDemo = { tenant: "DEMO", usuario: 1 };
    const rota = "/casos/cadastrar-novo-caso";
    const kAna = R.chaveRascunho(ana, rota, "caso:novo");
    const kBeto = R.chaveRascunho(beto, rota, "caso:novo");
    const kDemo = R.chaveRascunho(anaDemo, rota, "caso:novo");
    const t0 = 1_000_000;
    R.salvarRascunho(
      kAna,
      {
        descricao: "texto",
        senha: "segredo",
        confirmPassword: "segredo",
        arquivos: [new File(["x"], "a.pdf")],
        anexo: new Blob(["y"]),
        endereco: { cep: "30130-110", nova_senha: "z" },
      },
      t0,
    );
    const lido = R.lerRascunho(kAna, t0 + 1);
    const out = {
      lido,
      chavesDistintas: new Set([kAna, kBeto, kDemo]).size,
      betoVe: R.lerRascunho(kBeto, t0 + 1),
      demoVe: R.lerRascunho(kDemo, t0 + 1),
      cruAna: localStorage.getItem(kAna).includes("segredo"),
    };
    out.quaseVencido = !!R.lerRascunho(kAna, t0 + R.VALIDADE_RASCUNHO_MS);
    out.vencido = R.lerRascunho(kAna, t0 + R.VALIDADE_RASCUNHO_MS + 1);
    out.vencidoApagado = localStorage.getItem(kAna);
    R.salvarRascunho(kAna, { a: 1 }, t0);
    R.salvarRascunho(kBeto, { b: 1 }, Date.now());
    R.limparRascunhosExpirados();
    out.aposExpirados = Object.keys(localStorage).sort();
    R.salvarRascunho(kAna, { a: 1 });
    R.salvarRascunho(kDemo, { a: 2 });
    localStorage.setItem("unidade_ativa", "1");
    R.limparRascunhosDoUsuario(ana);
    out.aposLogout = Object.keys(localStorage).sort();
    localStorage.setItem(kBeto, "{corrompido");
    out.corrompido = R.lerRascunho(kBeto);
    out.corrompidoApagado = localStorage.getItem(kBeto);
    R.apagarRascunho(kDemo);
    out.aposApagar = Object.keys(localStorage);
    out.destinos = [
      "/plantao/orientacoes-juridicas/nova-orientacao-juridica?x=1",
      "//evil.example",
      "/\\evil.example",
      "/\t/evil.example",
      "https://evil.example/",
      "javascript:alert(1)",
      "/login",
      "",
      null,
    ].map(R.destinoInterno);
    out.login = [
      R.loginVoltandoPara({ pathname: "/casos/21/editar", search: "?a=1" }),
      R.loginVoltandoPara({ pathname: "/login", search: "" }),
    ];
    return out;
  });
  expect(r.lido.dados).toEqual({
    descricao: "texto",
    endereco: { cep: "30130-110" },
  });
  expect(r.lido.salvoEm).toBe(1_000_000);
  expect(r.cruAna).toBe(false);
  expect(r.chavesDistintas).toBe(3);
  expect(r.betoVe).toBeNull();
  expect(r.demoVe).toBeNull();
  expect(r.quaseVencido).toBe(true);
  expect(r.vencido).toBeNull();
  expect(r.vencidoApagado).toBeNull();
  expect(r.aposExpirados).toEqual([
    "gl:rascunho:v1:DAJ:2:/casos/cadastrar-novo-caso#caso:novo",
  ]);
  expect(r.aposLogout).toEqual([
    "gl:rascunho:v1:DAJ:2:/casos/cadastrar-novo-caso#caso:novo",
    "gl:rascunho:v1:DEMO:1:/casos/cadastrar-novo-caso#caso:novo",
    "unidade_ativa",
  ]);
  expect(r.corrompido).toBeNull();
  expect(r.corrompidoApagado).toBeNull();
  expect(r.aposApagar).toEqual(["unidade_ativa"]);
  expect(r.destinos).toEqual([
    "/plantao/orientacoes-juridicas/nova-orientacao-juridica?x=1",
    "/",
    "/",
    "/",
    "/",
    "/",
    "/",
    "/",
    "/",
  ]);
  expect(r.login).toEqual([
    "/login?redirectTo=%2Fcasos%2F21%2Feditar%3Fa%3D1",
    "/login",
  ]);
});

test("#326 F1 processo novo: parte nova pendente volta depois do login", async ({
  page,
}) => {
  const { db, errors } = await setup(page);
  const chamadas = await rotasParteNova(page, "**/api/processos");
  await sessaoQueVence(page, db, { repassarGravacoes: true });
  const url = "/processos/novo";
  await page.goto(url);
  await page.getByRole("combobox").filter({ hasText: "Espécie" }).click();
  await page.getByRole("option").first().click();
  await incluirParteNova(page);
  await vencerSessaoERelogar(page, db, url, () =>
    page.getByRole("button", { name: "Criar Processo" }).click(),
  );
  expect(chamadas.processo).toEqual([]);
  await expect(page.getByLabel("Lado de Empresa Nova Fictícia")).toHaveText(/Adversário/);
  await page.getByRole("button", { name: "Criar Processo" }).click();
  await expect.poll(() => chamadas.processo.length).toBe(1);
  expect(chamadas.processo[0].partes).toEqual([parteNovaEnviada]);
  expect(chamadas.gravacoes).toEqual([]);
  await expect(page).not.toHaveURL(/\/processos\/novo$/);
  expect(await rascunhosGuardados(page)).toEqual([]);
  expect(errors).toEqual([]);
});

test("#326 F1-F3 diálogo de processo: reabre após login com polo e parte nova; some após o 201", async ({
  page,
}) => {
  const { db } = await setup(page, {
    caso: { ...caso, clientes: [atendido], pode_editar_processos: true },
  });
  const chamadas = await rotasParteNova(page, "**/api/caso/21/processos");
  await sessaoQueVence(page, db, { repassarGravacoes: true });
  await page.goto("/casos/21?aba=processos");
  await page.getByRole("button", { name: /Novo Processo/i }).first().click();
  let dialogo = page.getByRole("dialog");
  await dialogo.getByRole("combobox").filter({ hasText: "Espécie" }).click();
  await page.getByRole("option").first().click();
  await dialogo.getByLabel("Polo de Pessoa Teste").click();
  await page.getByRole("option", { name: /ativo/i }).click();
  await incluirParteNova(page, dialogo);
  // F3: depois do login, o diálogo reabre sozinho com o rascunho.
  await vencerSessaoERelogar(page, db, "/casos/21?aba=processos", () =>
    dialogo.getByRole("button", { name: "Criar Processo" }).click(),
  );
  dialogo = page.getByRole("dialog");
  await expect(dialogo.getByLabel("Polo de Pessoa Teste")).toHaveText(/ativo/i);
  await expect(dialogo.getByLabel("Lado de Empresa Nova Fictícia")).toHaveText(/Adversário/);
  await dialogo.getByRole("button", { name: "Criar Processo" }).click();
  await expect.poll(() => chamadas.processo.length).toBe(1);
  expect(chamadas.processo[0].partes).toEqual([
    { id_atendido: 11, polo: "ativo", lado: "representado" },
    parteNovaEnviada,
  ]);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  // F2: nada sobra depois do 201, nem após o diálogo terminar de fechar.
  await page.waitForTimeout(2000);
  expect(await rascunhosGuardados(page)).toEqual([]);
  await page.getByRole("button", { name: /Novo Processo/i }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByTestId("aviso-rascunho")).toHaveCount(0);
});

test("#326 F2-F3 diálogo de evento: reabre com o rascunho, sem arquivos, e some após o 201", async ({
  page,
}) => {
  await setup(page);
  let enviado = 0;
  await page.route("**/api/caso/21/eventos", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    enviado++;
    return route.fulfill({ status: 201, json: { success: true, data: { id: 5 } } });
  });
  const chave = "gl:rascunho:v1:ENS:1:/casos/21#evento:novo";
  await page.addInitScript((k) => {
    if (!sessionStorage.getItem("semeado")) {
      sessionStorage.setItem("semeado", "1");
      localStorage.setItem(k, JSON.stringify({
        dados: { tipo: "reuniao", data_evento: "2026-12-10", descricao: "Audiência digitada antes do 401" },
        salvoEm: Date.now(),
      }));
    }
  }, chave);
  await page.goto("/casos/21");
  const dialogo = page.getByRole("dialog");
  await expect(dialogo.getByTestId("aviso-rascunho")).toBeVisible();
  await expect(dialogo.locator("[name=descricao]")).toHaveValue("Audiência digitada antes do 401");
  await dialogo.locator("[name=descricao]").fill("Audiência revisada");
  await expect.poll(() => page.evaluate((k) => localStorage.getItem(k), chave)).toContain("revisada");
  const guardado = JSON.parse(await page.evaluate((k) => localStorage.getItem(k), chave));
  expect(Object.keys(guardado.dados)).not.toContain("arquivos");
  await dialogo.getByRole("button", { name: "Criar Evento" }).click();
  await expect.poll(() => enviado).toBe(1);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.waitForTimeout(2000);
  expect(await rascunhosGuardados(page)).toEqual([]);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Caso #21" })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});

test("#326 F4 login não pede /favicon.ico", async ({ page }) => {
  const pedidos = [];
  page.on("request", (r) => {
    if (new URL(r.url()).pathname === "/favicon.ico") pedidos.push(r.url());
  });
  await page.goto("/login");
  await expect(page.getByRole("button", { name: "Entrar" })).toBeVisible();
  await page.waitForTimeout(500);
  expect(pedidos).toEqual([]);
  await expect(page.locator('head link[rel="icon"]').first()).toHaveAttribute("href", /\/favicon-32x32\.png$/);
});

// Textos usam o tenant da sessão (sigla sem artigo), nunca DAJ/UFMG fixos.
test("textos de partes citam o tenant da sessão, não a DAJ", async ({ page }) => {
  const { errors } = await setupProcesso(page);
  await page.goto("/processos/51");
  await expect(page.getByText("Lado: parte representada por ENS, adversária ou interessada.")).toBeVisible();
  await page.goto("/processos/51/editar");
  await expect(page.getByText("cada uma com o lado: representada por ENS, adversária ou interessada.")).toBeVisible();
  await expect(page.locator("body")).not.toContainText("DAJ");
  expect(errors).toEqual([]);
});
for (const [instituicao, rotulo] of [
  ["Universidade Ensaio", "Vínculo com Universidade Ensaio: integrante ou ex-integrante"],
  [null, "Vínculo com a instituição: integrante ou ex-integrante"],
]) {
  test(`como conheceu: vínculo com a instituição do tenant (${instituicao ?? "sem instituição"})`, async ({ page }) => {
    const { errors } = await setup(page, {
      user: { ...user, tenant: { sigla: "ENS", instituicao, djen_ativo: false } },
      atendido: { ...atendido, como_conheceu: "integ" },
    });
    await page.goto("/plantao/atendidos-assistidos/11");
    await expect(page.getByText("Como conheceu ENS")).toBeVisible();
    await expect(page.getByText(rotulo)).toBeVisible();
    // O rodapé credita a UFMG (autoria do software); o conteúdo não cita.
    await expect(page.locator("main").last()).not.toContainText("UFMG");
    expect(errors).toEqual([]);
  });
}
test("termos de uso trocam a DAJ pelo tenant da sessão", async ({ page }) => {
  const { errors } = await setup(page);
  await page.goto("/termos-de-uso");
  await expect(page.getByText("em subordinação a ENS")).toBeVisible();
  await expect(page.locator("main").last()).not.toContainText("DAJ");
  expect(errors).toEqual([]);
});

// Partes, classes e varas longas como as da PJUFMG: a tabela larga empurrava as
// ações para fora da tela em 1280–1440 px, sem rolagem lateral visível.
const processoLongo = (id, id_caso) => ({
  id, id_caso, unidade_id: 1, status: true, total_publicacoes: 12,
  especie: "Procedimento Comum Cível - Ação de Reconhecimento e Dissolução de União Estável",
  numero: "50012345620248130024", numero_cnj: null, identificacao: null,
  vara: "2ª Vara de Família da Comarca de Belo Horizonte - Tribunal de Justiça do Estado de Minas Gerais",
  data_distribuicao: "2024-03-15",
  partes: ["Maria Aparecida dos Santos Oliveira de Souza", "Instituto Nacional do Seguro Social - INSS",
    "Companhia Energética de Minas Gerais - CEMIG Distribuição S.A."],
  etiquetas: [1, 2, 3, 4].map((e) => ({ id: e, nome: `Etiqueta prioritária ${e}`, cor: "#2563eb" })),
});
for (const largura of [390, 1280, 1366, 1440, 1920])
  test(`lista de processos: ações visíveis sem rolagem lateral em ${largura}px`, async ({ page }) => {
    await page.setViewportSize({ width: largura, height: 900 });
    const { errors } = await setup(page);
    const items = [processoLongo(91, 21), processoLongo(92, null)];
    await page.route("**/api/processos?*", (r) => r.fulfill({ json: { success: true,
      data: { items, total: 2, page: 1, per_page: 20, total_pages: 1 } } }));
    await page.route("**/api/etiquetas*", (r) => r.fulfill({ json: { success: true, data: [] } }));
    await page.goto("/processos");
    const linha = page.getByRole("row").filter({ hasText: "5001234-56.2024.8.13.0024" }).first();
    await expect(linha).toBeVisible();
    await linha.scrollIntoViewIfNeeded();
    if (process.env.SHOTS_DIR)
      await page.screenshot({ path: `${process.env.SHOTS_DIR}/processos-${largura}.png`, fullPage: true });
    for (const nome of ["Ver processo", "Editar processo", "Abrir caso"])
      await expect(linha.getByTitle(nome)).toBeInViewport({ ratio: 1 });
    // A página não rola para o lado: só a tabela, se precisar.
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(largura);
    expect(errors).toEqual([]);
  });

// Tabela larga dentro de `grid gap-6` esticava o cartão e a página (casos,
// atendidos); no DJEN, o cabeçalho passava da borda no celular.
const nomeLongo = "Maria Aparecida dos Santos Oliveira de Souza Pereira da Silva Albuquerque";
const telasLargura = {
  casos: ["/casos", "**/api/caso?*", { items: [{ ...caso, area_direito: "civel", data_criacao: "2026-01-01T10:00:00",
    estagiario: { id: 1, nome: nomeLongo }, clientes: [{ id: 11, nome: nomeLongo }, { id: 12, nome: nomeLongo }] }],
    total: 1, page: 1, per_page: 20, total_pages: 1 }],
  atendidos: ["/plantao/atendidos-assistidos", "**/api/atendido?*", { items: [{ ...atendido, nome: nomeLongo,
    is_assistido: true }], total: 1, page: 1, per_page: 20, total_pages: 1 }],
  "djen-monitoramento": ["/djen/monitoramento", "**/api/djen/monitoramentos?*", paginaMonitor([],
    "http://x/?page=1")],
};
for (const [tela, [url, rota, data]] of Object.entries(telasLargura))
  for (const largura of [390, 1280, 1366, 1440, 1920])
    test(`${tela}: página não rola para o lado em ${largura}px`, async ({ page }) => {
      await page.setViewportSize({ width: largura, height: 900 });
      const { errors } = await setup(page, { user: { ...user, tenant: { sigla: "ENS", djen_ativo: true } } });
      await page.route(rota, (r) => r.fulfill({ json: { success: true, data } }));
      await page.goto(url);
      await expect(page.locator("h1")).toBeVisible();
      if (tela !== "djen-monitoramento") await expect(page.getByText(nomeLongo).first()).toBeVisible();
      if (process.env.SHOTS_DIR)
        await page.screenshot({ path: `${process.env.SHOTS_DIR}/${tela}-${largura}.png` });
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(largura);
      expect(errors).toEqual([]);
    });

// Seletor de responsável do evento: /api/user/ é só do admin; os demais papéis
// usam /api/user/responsaveis (id, nome, urole).
for (const urole of ["prof", "orient", "estag_direito", "colab_proj", "colab_ext"]) {
  test(`evento: ${urole} escolhe o responsável sem chamar /api/user/`, async ({ page }) => {
    const { errors } = await setup(page, { user: { ...user, urole } });
    const evento = {
      id: 7, id_caso: 21, tipo: "reuniao", descricao: "Reunião", arquivos: [],
      data_evento: "2026-12-10", data_criacao: "2026-12-01", id_criado_por: 1,
      status: true, origem: "manual",
    };
    const listagemAdmin = [];
    const enviados = [];
    await page.route("**/api/user/?**", (route) => {
      listagemAdmin.push(route.request().url());
      return route.fulfill({ status: 403, json: { success: false, error: { message: "Proibido" } } });
    });
    await page.route("**/api/user/responsaveis?**", (route) => {
      const busca = new URL(route.request().url()).searchParams.get("search");
      const items = [{ id: 9, nome: "Eduardo Fictício", urole: "orient" }].filter(
        (u) => !busca || u.nome.includes(busca),
      );
      return route.fulfill({ json: { success: true, data: { items, total: items.length, page: 1, per_page: 50, total_pages: 1 } } });
    });
    await page.route("**/api/caso/21/eventos/7", (route) => {
      if (route.request().method() === "PUT") {
        enviados.push(route.request().postData());
        return route.fulfill({ json: { success: true, data: evento } });
      }
      return route.fulfill({ json: { success: true, data: evento } });
    });
    await page.goto("/casos/21/eventos/7/editar");
    await page.getByRole("button", { name: "Selecionar Usuário" }).click();
    const dialogo = page.getByRole("dialog");
    await dialogo.getByPlaceholder("Buscar por nome").fill("Eduardo");
    await dialogo.getByText("Eduardo Fictício", { exact: true }).click();
    await dialogo.getByRole("button", { name: "Confirmar Seleção" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await expect(page.getByText("Eduardo Fictício")).toBeVisible();
    await page.getByRole("button", { name: /Salvar/ }).click();
    await expect.poll(() => enviados.length).toBe(1);
    expect(enviados[0]).toMatch(/name="id_usuario_responsavel"\r\n\r\n9\r\n/);
    expect(listagemAdmin).toEqual([]);
    expect(errors).toEqual([]);
  });
}
// --- Detalhe do caso em abas (#324) -------------------------------------------
const orientadora = { ...structuredClone(user), id: 2, nome: "Orientadora Fictícia", urole: "orient" };
const estagiaria = { ...structuredClone(user), id: 5, nome: "Estagiária Fictícia", urole: "estag_direito" };
const NOME_LONGO = "Maria Aparecida dos Santos Albuquerque Vasconcelos de Oliveira Figueiredo Junqueira";

function eventoFicticio(n, tipo = "reuniao") {
  return { id: n, num_evento: n, tipo, descricao: `Evento fictício ${n}`, data_evento: "2026-12-01",
    origem: "manual", id_criado_por: 1, usuario_responsavel: "Responsável Fictício" };
}

// Eventos e histórico paginados como na API (10 e 20 por página); registra as consultas.
async function rotasCasoAbas(page, { eventos = 0, historico = 0 } = {}) {
  const consultas = { eventos: [], historico: [] };
  const todos = Array.from({ length: eventos }, (_, i) => eventoFicticio(i + 1, i % 2 ? "contato" : "reuniao"));
  await page.route(/\/api\/caso\/21\/eventos(\?.*)?$/, (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const q = new URL(route.request().url()).searchParams;
    consultas.eventos.push(Object.fromEntries(q));
    const lista = todos.filter((e) => !q.get("tipo") || e.tipo === q.get("tipo"));
    const pagina = Number(q.get("page") || 1), por = Number(q.get("per_page") || 10);
    return route.fulfill({ json: { success: true, data: {
      items: lista.slice((pagina - 1) * por, pagina * por), total: lista.length, page: pagina, per_page: por,
      total_pages: Math.ceil(lista.length / por) } } });
  });
  await page.route(/\/api\/caso\/21\/historico(\?.*)?$/, (route) => {
    const q = new URL(route.request().url()).searchParams;
    consultas.historico.push(Object.fromEntries(q));
    const pagina = Number(q.get("page") || 1);
    const items = Array.from({ length: Math.max(0, Math.min(20, historico - (pagina - 1) * 20)) }, (_, i) => ({
      id: (pagina - 1) * 20 + i + 1, acao: "edicao", descricao: `Registro ${(pagina - 1) * 20 + i + 1}`,
      data: "2026-12-01T10:00:00", usuario: { nome: "Admin Teste" } }));
    return route.fulfill({ json: { success: true, data: { items, total: historico, page: pagina, per_page: 20,
      total_pages: Math.ceil(historico / 20) } } });
  });
  return consultas;
}

const abaAtual = (page) =>
  page.getByRole("navigation", { name: "Seções do caso" }).locator('[aria-current="page"]');

for (const [situacao, texto] of [
  ["aguardando_deferimento", "Aguardando Deferimento"], ["ativo", "Ativo"], ["deferido", "Ativo"],
  ["indeferido", "Indeferido"], ["arquivado", "Arquivado"], ["solucionado", "Solucionado"], ["estranho", "estranho"],
]) {
  test(`caso abas: selo de deferimento ${situacao} separado do status`, async ({ page }) => {
    const { errors } = await setup(page, { caso: { ...caso, situacao_deferimento: situacao, status: situacao !== "ativo" } });
    await page.goto("/casos/21");
    await expect(page.getByTestId("selo-deferimento")).toHaveText(`Deferimento: ${texto}`);
    await expect(page.getByTestId("selo-status")).toHaveText(`Status: ${situacao !== "ativo" ? "Ativo" : "Inativo"}`);
    expect(errors).toEqual([]);
  });
}

test("caso abas: cabeçalho, descrição com justificativa, responsáveis e clientes sem o card antigo", async ({ page }) => {
  const { errors } = await setup(page, { caso: { ...caso, sub_area: "familia", descricao: "<p>Linha 1</p><p>Linha 2</p>",
    justif_indeferimento: "Renda acima do limite", orientador: orientadora, estagiario: null, colaborador: null,
    clientes: [atendido] } });
  await page.goto("/casos/21");
  await expect(page.getByText("Cível · familia")).toBeVisible();
  await expect(page.getByText("Unidade: Belo Horizonte")).toBeVisible();
  await expect(page.getByText("Informações do Caso")).toHaveCount(0);
  await expect(page.getByText("Justificativa de Indeferimento")).toBeVisible();
  await expect(page.getByText("Renda acima do limite")).toBeVisible();
  // A API entrega o texto antigo com cada linha num parágrafo.
  await expect(page.locator(".texto-rico p")).toHaveText(["Linha 1", "Linha 2"]);
  const responsaveis = page.locator("dl");
  await expect(responsaveis.getByRole("link", { name: "Admin Teste" })).toHaveAttribute("href", "/usuarios/1?caso=21");
  await expect(responsaveis.getByRole("link", { name: "Orientadora Fictícia" })).toHaveAttribute("href", "/usuarios/2?caso=21");
  await expect(responsaveis.getByText("--")).toHaveCount(2);
  // Uma vez no cabeçalho (atendidos) e outra no card Clientes.
  await expect(page.getByText("Pessoa Teste", { exact: true })).toHaveCount(2);
  await expect(page.getByRole("link", { name: "Ver cliente" })).toHaveAttribute("href", "/plantao/atendidos-assistidos/11");
  // Auditoria sai da primeira dobra e vai para a aba dela.
  await expect(page.getByText("Informações de Auditoria")).toHaveCount(0);
  await abrirAbaCaso(page, "Auditoria");
  await expect(page.getByText("Informações de Auditoria")).toBeVisible();
  await expect(page.getByText("Criado Por")).toBeVisible();
  expect(errors).toEqual([]);
});

test("caso abas: descrição vazia e sem clientes mostram estado vazio", async ({ page }) => {
  const { errors } = await setup(page, { caso: { ...caso, descricao: "" } });
  await page.goto("/casos/21");
  await expect(page.getByText("Sem descrição informada.")).toBeVisible();
  await expect(page.getByText("Nenhum cliente vinculado a este caso.")).toBeVisible();
  expect(errors).toEqual([]);
});

test("caso abas: contadores, padrão Caso, URL, Voltar/Avançar e recarga", async ({ page }) => {
  const { errors } = await setup(page, { caso: { ...caso,
    processos: [{ id: 5, especie: "Ação", numero: null, status: true, id_caso: 21 },
      { id: 6, especie: "Inativo", numero: null, status: false, id_caso: 21 }],
    arquivos: [{ id: 7, link_arquivo: "abc_peticao.pdf", id_caso: 21 }] } });
  await rotasCasoAbas(page, { eventos: 25, historico: 45 });
  await page.route("**/api/caso/21/lembretes", (r) => r.fulfill({ json: { success: true, data: [
    { id: 3, num_lembrete: 1, descricao: "Ligar", data_lembrete: "2026-12-10", status: true }] } }));
  await page.goto("/casos/21?aba=inexistente");
  const nav = page.getByRole("navigation", { name: "Seções do caso" });
  // Caso é a primeira aba e a padrão: descrição, responsáveis e clientes, sem contador.
  await expect(abaAtual(page)).toHaveText("Caso");
  await expect(page.getByText("Descrição original")).toBeVisible();
  await expect(page.getByText("Responsáveis", { exact: true })).toBeVisible();
  await expect(nav.getByRole("link").first()).toHaveText("Caso");
  for (const [nome, n] of [["Processos", "1"], ["Arquivos", "1"], ["Eventos", "25"], ["Lembretes", "1"], ["Histórico", "45"]])
    await expect(nav.getByRole("link", { name: new RegExp(`^${nome}`) })).toHaveText(new RegExp(`${nome}\\s*${n}`));
  await expect(nav.getByRole("link", { name: "Auditoria" })).toHaveText("Auditoria");
  await abrirAbaCaso(page, "Processos");
  await expect(page.getByRole("link", { name: "Ação", exact: true })).toBeVisible();
  await expect(page.getByRole("link", { name: "Inativo" })).toHaveCount(0);
  await expect(page.getByText("Descrição original")).toHaveCount(0);
  // O cabeçalho fica fixo acima das abas.
  await expect(page.getByRole("heading", { name: "Caso #21" })).toBeVisible();
  await expect(page.getByTestId("selo-deferimento")).toBeVisible();

  await abrirAbaCaso(page, "Eventos");
  await expect(page).toHaveURL(/\/casos\/21\?aba=eventos$/);
  await expect(page.getByText("Evento fictício 1", { exact: true })).toBeVisible();
  // A lista traz o responsável como texto (ListEvento), não como objeto.
  await expect(page.getByRole("row").filter({ hasText: "Evento fictício 1" }).first()).toContainText("Responsável Fictício");
  await expect(page.getByRole("button", { name: "Novo Processo" })).toHaveCount(0);
  await abrirAbaCaso(page, "Histórico");
  await expect(page).toHaveURL(/\?aba=historico$/);
  await page.goBack();
  await expect(abaAtual(page)).toHaveText(/Eventos/);
  await page.goBack();
  await expect(abaAtual(page)).toHaveText(/Processos/);
  await page.goForward();
  await expect(abaAtual(page)).toHaveText(/Eventos/);
  await page.reload();
  await expect(abaAtual(page)).toHaveText(/Eventos/);
  await page.goto("/casos/21?aba=lembretes");
  await expect(abaAtual(page)).toHaveText(/Lembretes/);
  await expect(page.getByText("#1 — Ligar")).toBeVisible();
  expect(errors).toEqual([]);
});

test("caso abas: paginação e filtros de eventos na URL, com total geral na aba", async ({ page }) => {
  const { errors } = await setup(page);
  const consultas = await rotasCasoAbas(page, { eventos: 25 });
  await page.goto("/casos/21?aba=eventos");
  await expect(page.getByText("Evento fictício 1", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /próxima|seguinte/i }).click();
  await expect(page).toHaveURL(/eventos_page=2/);
  await expect(page.getByText("Evento fictício 11", { exact: true })).toBeVisible();
  await expect(page.getByText("Evento fictício 1", { exact: true })).toHaveCount(0);
  expect(consultas.eventos.at(-1)).toEqual({ page: "2" });

  await page.getByLabel("Filtrar eventos por tipo").click();
  await page.getByRole("option", { name: "Contato" }).click();
  await expect(page).toHaveURL(/evento_tipo=contato/);
  await expect(page).not.toHaveURL(/eventos_page/);
  await expect(page.getByTestId("eventos-filtrados")).toHaveText("(12 de 25 com os filtros)");
  await expect(abaAtual(page)).toHaveText(/Eventos\s*25/);
  // A API recebe só o que aceita, com os nomes dela.
  expect(consultas.eventos).toContainEqual({ tipo: "contato" });
  expect(consultas.eventos).toContainEqual({ per_page: "1" });
  expect(consultas.eventos.every((c) => !("aba" in c) && !("evento_tipo" in c))).toBe(true);
  await page.reload();
  await expect(page.getByLabel("Filtrar eventos por tipo")).toHaveText("Contato");
  await expect(page.getByTestId("eventos-filtrados")).toBeVisible();
  // Trocar de aba não busca de novo.
  const antes = consultas.eventos.length;
  await abrirAbaCaso(page, "Processos");
  await abrirAbaCaso(page, "Eventos");
  expect(consultas.eventos.length).toBe(antes);
  expect(errors).toEqual([]);
});

test("caso abas: histórico paginado de verdade", async ({ page }) => {
  const { errors } = await setup(page);
  const consultas = await rotasCasoAbas(page, { historico: 45 });
  await page.goto("/casos/21?aba=historico");
  await expect(page.getByText("Registro 1", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /próxima|seguinte/i }).click();
  await expect(page).toHaveURL(/aba=historico&historico_page=2$/);
  await expect(page.getByText("Registro 21", { exact: true })).toBeVisible();
  await expect(page.getByText("Registro 1", { exact: true })).toHaveCount(0);
  expect(consultas.historico.at(-1)).toEqual({ page: "2" });
  expect(errors).toEqual([]);
});

test("caso abas: retorno à aba de origem a partir de evento, edição e perfil", async ({ page }) => {
  const { errors, writes } = await setup(page, { caso: { ...caso, orientador: orientadora }, user2: orientadora });
  await rotasCasoAbas(page, { eventos: 1 });
  await page.route("**/api/caso/21/eventos/1", (r) => r.fulfill({ json: { success: true, data: { ...eventoFicticio(1),
    usuario_responsavel: { id: 1, nome: "Admin Teste" }, status: true, data_criacao: "2026-12-01T10:00:00", criado_por: { nome: "Admin Teste" }, arquivos: [] } } }));
  await page.goto("/casos/21?aba=eventos");
  await page.getByRole("link", { name: "Ver" }).first().click();
  await expect(page).toHaveURL(/\/casos\/21\/eventos\/1$/);
  await page.getByRole("link", { name: "Voltar" }).click();
  await expect(page).toHaveURL(/\/casos\/21\?aba=eventos$/);
  await expect(abaAtual(page)).toHaveText(/Eventos/);

  await abrirAbaCaso(page, "Lembretes");
  await page.getByRole("link", { name: "Editar" }).click();
  await expect(page).toHaveURL(/\/casos\/21\/editar\?aba=lembretes$/);
  await expect(page.getByRole("link", { name: "Voltar" })).toHaveAttribute("href", "/casos/21?aba=lembretes");
  await page.locator('[name="descricao"]').fill("Descrição revisada");
  await page.getByRole("button", { name: "Salvar Alterações" }).click();
  await expect(page).toHaveURL(/\/casos\/21\?aba=lembretes$/);
  expect(writes.at(-1).body.descricao).toBe("<p>Descrição revisada</p>");

  // Responsáveis ficam na aba Caso; o perfil completo (admin) volta a ela.
  await abrirAbaCaso(page, "Caso");
  await expect(page.getByText("Descrição revisada")).toBeVisible();
  await page.getByRole("link", { name: "Orientadora Fictícia" }).click();
  await expect(page).toHaveURL(/\/usuarios\/2\?caso=21$/);
  await expect(page.getByText("Dados Pessoais")).toBeVisible();
  await page.getByRole("link", { name: "Voltar ao caso" }).click();
  await expect(page).toHaveURL(/\/casos\/21$/);
  await expect(abaAtual(page)).toHaveText("Caso");
  expect(errors).toEqual([]);
});

test("caso abas: processo aberto pelo caso volta para Processos", async ({ page }) => {
  const estado = await setupProcesso(page);
  await page.goto("/processos/51");
  await expect(page.getByRole("link", { name: "Voltar" })).toHaveAttribute("href", "/casos/21?aba=processos");
  await page.getByRole("link", { name: "Voltar" }).click();
  await expect(abaAtual(page)).toHaveText(/Processos/);
  expect(estado.errors).toEqual([]);
});

for (const papel of ["orient", "prof", "estag_direito", "colab_ext", "colab_proj"]) {
  test(`perfil de contato (#324): ${papel} vê telefone e OAB do responsável, sem dados pessoais`, async ({ page }) => {
    const { errors } = await setup(page, { user: { ...estagiaria, urole: papel },
      caso: { ...caso, orientador: { ...orientadora, oab: "123456/MG" } } });
    const pedidos = [];
    page.on("request", (r) => pedidos.push(new URL(r.url()).pathname));
    await page.route("**/api/caso/21/responsaveis/2", (r) => r.fulfill({ json: { success: true, data: {
      id: 2, nome: "Orientadora Fictícia", urole: "orient", email: "orient@example.test",
      telefone: "(31) 3333-0000", celular: "(31) 98888-0000", oab: "123456/MG", posicoes: ["Orientador"] } } }));
    await page.goto("/casos/21");
    await page.getByRole("link", { name: "Orientadora Fictícia" }).click();
    await expect(page).toHaveURL(/\/usuarios\/2\?caso=21$/);
    await expect(page.getByRole("heading", { name: "Orientadora Fictícia" })).toBeVisible();
    for (const texto of ["(31) 3333-0000", "(31) 98888-0000", "orient@example.test", "123456/MG", "Orientador"])
      await expect(page.getByText(texto, { exact: true }).first()).toBeVisible();
    for (const texto of ["CPF", "RG", "Endereço", "Data de Nascimento", "Editar", "Alterar Senha"])
      await expect(page.getByText(texto, { exact: true })).toHaveCount(0);
    expect(pedidos).not.toContain("/api/user/2");
    await page.getByRole("link", { name: "Voltar ao caso" }).click();
    await expect(page).toHaveURL(/\/casos\/21$/);
    expect(errors).toEqual([]);
  });
}

test("perfil de contato (#324): vínculo recusado pelo servidor não mostra dados", async ({ page }) => {
  await setup(page, { user: estagiaria });
  await page.route("**/api/caso/21/responsaveis/9", (r) => r.fulfill({ status: 404,
    json: { success: false, error: { message: "Responsável não encontrado" } } }));
  await page.goto("/usuarios/9?caso=21");
  await expect(page.getByText("Responsável não encontrado")).toBeVisible();
  // Sem contexto de caso, segue o bloqueio de antes.
  await page.goto("/usuarios/9");
  await expect(page.getByText("Você não tem permissão para visualizar usuários.")).toBeVisible();
});

test("caso abas #471: rascunho de evento reabre na aba Eventos, sem passo extra no histórico", async ({ page }) => {
  await setup(page);
  const chave = "gl:rascunho:v1:ENS:1:/casos/21#evento:novo";
  await page.addInitScript((k) => {
    if (!sessionStorage.getItem("semeado")) {
      sessionStorage.setItem("semeado", "1");
      localStorage.setItem(k, JSON.stringify({ dados: { tipo: "reuniao", data_evento: "2026-12-10",
        descricao: "Digitado antes do 401" }, salvoEm: Date.now() }));
    }
  }, chave);
  await page.goto("/casos");
  await page.goto("/casos/21?aba=historico");
  const dialogo = page.getByRole("dialog");
  await expect(dialogo.locator("[name=descricao]")).toHaveValue("Digitado antes do 401");
  await expect(page).toHaveURL(/\/casos\/21\?aba=eventos$/);
  // A chave usa só o caminho: a aba não cria outro rascunho.
  await dialogo.locator("[name=descricao]").fill("Digitado e revisado");
  await expect.poll(() => page.evaluate((k) => localStorage.getItem(k), chave)).toContain("revisado");
  expect(await rascunhosGuardados(page)).toHaveLength(1);
  await page.keyboard.press("Escape");
  await expect(abaAtual(page)).toHaveText(/Eventos/);
  await page.goBack();
  await expect(page).toHaveURL(/\/casos$/);
});

test("caso abas #471: rascunho de processo leva à aba Processos", async ({ page }) => {
  await setup(page, { caso: { ...caso, clientes: [atendido] } });
  await page.addInitScript(() => {
    if (!sessionStorage.getItem("semeado")) {
      sessionStorage.setItem("semeado", "1");
      localStorage.setItem("gl:rascunho:v1:ENS:1:/casos/21#processo:novo:21",
        JSON.stringify({ dados: { especie: "Ação", numero: "" }, salvoEm: Date.now() }));
    }
  });
  let confirmacoes = 0;
  page.on("dialog", (d) => { confirmacoes++; d.dismiss(); });
  await page.goto("/casos/21?aba=lembretes");
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page).toHaveURL(/\/casos\/21\?aba=processos$/);
  await expect(abaAtual(page)).toHaveText(/Processos/);
  // Fechado o diálogo, trocar de aba não esbarra no aviso de alterações não salvas.
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await abrirAbaCaso(page, "Eventos");
  expect(confirmacoes).toBe(0);
});

test("caso abas: celular 390 px sem rolagem horizontal da página em nenhuma aba", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const longo = { ...orientadora, nome: NOME_LONGO };
  const { errors } = await setup(page, { caso: { ...caso, descricao: "x".repeat(300), orientador: longo,
    clientes: [{ ...atendido, nome: NOME_LONGO }],
    processos: [{ id: 5, especie: "Ação de alimentos com nome bem comprido", numero: "50012345620248130024", status: true, id_caso: 21 }],
    arquivos: [{ id: 7, link_arquivo: `abc_${"peticao_inicial_".repeat(8)}.pdf`, id_caso: 21 }] } });
  await rotasCasoAbas(page, { eventos: 12, historico: 3 });
  await page.route("**/api/caso/21/lembretes", (r) => r.fulfill({ json: { success: true, data: [
    { id: 3, num_lembrete: 1, descricao: "y".repeat(200), data_lembrete: "2026-12-10", status: true }] } }));
  for (const aba of ["caso", "processos", "arquivos", "eventos", "lembretes", "historico", "auditoria"]) {
    await page.goto(`/casos/21?aba=${aba}`);
    // A faixa de abas rola sozinha: a aba ativa fica inteira dentro da largura da tela.
    const caixa = await abaAtual(page).boundingBox();
    expect(caixa.x, aba).toBeGreaterThanOrEqual(0);
    expect(caixa.x + caixa.width, aba).toBeLessThanOrEqual(390);
    const largura = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(largura, aba).toBeLessThanOrEqual(390);
  }
  expect(errors).toEqual([]);
});

test("caso abas: subir e excluir arquivo atualiza painel e contador; trocar de aba mantém a lista", async ({ page }) => {
  const { errors } = await setup(page);
  let liberarUpload;
  const uploadPendente = new Promise((r) => (liberarUpload = r));
  await page.route("**/api/caso/21/arquivos", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    await uploadPendente;
    return route.fulfill({ status: 201, json: { success: true, data: { id: 9, link_arquivo: "abc_contrato.pdf", indisponivel_origem: false } } });
  });
  await page.route("**/api/caso/21/arquivos/9", (route) =>
    route.fulfill({ json: { success: true, data: null } }));
  await page.goto("/casos/21?aba=arquivos");
  const aba = page.getByRole("navigation", { name: "Seções do caso" }).getByRole("link", { name: /^Arquivos/ });
  await expect(aba).toHaveText(/Arquivos\s*0/);
  await page.getByTestId("input-envio").setInputFiles({ name: "contrato.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4") });
  await expect(page.getByRole("progressbar", { name: "Enviando contrato.pdf" })).toBeVisible();
  // Sair da aba no meio do envio não perde o resultado.
  await abrirAbaCaso(page, "Eventos");
  liberarUpload();
  await expect(aba).toHaveText(/Arquivos\s*1/);
  await abrirAbaCaso(page, "Arquivos");
  await expect(page.getByText("abc_contrato.pdf", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Ações de abc_contrato.pdf" }).click();
  await page.getByRole("menuitem", { name: "Excluir" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Excluir" }).click();
  await expect(page.getByText("Nenhum arquivo anexado.")).toBeVisible();
  await expect(aba).toHaveText(/Arquivos\s*0/);
  expect(errors).toEqual([]);
});

// --- Retornos explícitos (relatório do #480, F1 e F2) -------------------------
test("caso abas F1: Cancelar da edição volta à aba de origem", async ({ page }) => {
  const { errors, writes } = await setup(page);
  // O formulário pede confirmação ao sair (taintedMessage); aceitar mantém o destino em teste.
  page.on("dialog", (d) => d.accept());
  await page.goto("/casos/21?aba=arquivos");
  await page.getByRole("link", { name: "Editar" }).click();
  await expect(page).toHaveURL(/\/casos\/21\/editar\?aba=arquivos$/);
  await expect(page.getByRole("link", { name: "Cancelar" })).toHaveAttribute("href", "/casos/21?aba=arquivos");
  await page.getByRole("link", { name: "Cancelar" }).click();
  await expect(page).toHaveURL(/\/casos\/21\?aba=arquivos$/);
  await expect(abaAtual(page)).toHaveText(/Arquivos/);
  // Sem aba de origem, volta ao caso (aba padrão), não à lista.
  await page.goto("/casos/21/editar");
  await expect(page.getByRole("link", { name: "Cancelar" })).toHaveAttribute("href", "/casos/21");
  // Ao cadastrar um caso novo, Cancelar continua indo para a lista.
  await page.goto("/casos/cadastrar-novo-caso");
  await expect(page.getByRole("link", { name: "Cancelar" })).toHaveAttribute("href", "/casos");
  expect(writes).toEqual([]);
  expect(errors).toEqual([]);
});

test("processo F2: Voltar aberto direto (ou em nova aba) leva ao caso, nunca a about:blank", async ({ page }) => {
  const estado = await setupProcesso(page);
  await page.goto("/processos/51");
  const voltar = page.getByRole("link", { name: "Voltar" });
  await expect(voltar).toHaveAttribute("href", "/casos/21?aba=processos");
  await voltar.click();
  await expect(page).toHaveURL(/\/casos\/21\?aba=processos$/);
  await expect(page.getByRole("heading", { name: "Caso #21" })).toBeVisible();
  // Processo sem caso volta para a lista de processos.
  estado.processo.id_caso = null;
  await page.goto("/processos/51");
  await expect(page.getByRole("link", { name: "Voltar" })).toHaveAttribute("href", "/processos");
  expect(estado.errors).toEqual([]);
});

test("processo F2: Voltar vindo de outra tela do sistema retorna a ela com a query", async ({ page }) => {
  const estado = await setupProcesso(page);
  await page.route("**/api/caso/21", (r) => r.fulfill({ json: { success: true, data: {
    ...caso, processos: [{ id: 51, especie: "Ação", numero: null, status: true, id_caso: 21 }] } } }));
  await page.goto("/casos/21?aba=processos&evento_tipo=contato");
  await page.getByRole("link", { name: "Ação", exact: true }).click();
  await expect(page).toHaveURL(/\/processos\/51$/);
  await page.getByRole("link", { name: "Voltar" }).click();
  await expect(page).toHaveURL(/\/casos\/21\?aba=processos&evento_tipo=contato$/);
  expect(estado.errors).toEqual([]);
});

test("caso abas: teclado percorre as abas no topo e Enter troca a seção", async ({ page }) => {
  const { errors } = await setup(page);
  await page.goto("/casos/21");
  const nav = page.getByRole("navigation", { name: "Seções do caso" });
  // As abas vêm logo depois do cabeçalho, antes da descrição.
  const [yNav, yDescricao] = await Promise.all([
    nav.boundingBox().then((b) => b.y),
    page.getByText("Descrição", { exact: true }).boundingBox().then((b) => b.y),
  ]);
  expect(yNav).toBeLessThan(yDescricao);
  await nav.getByRole("link", { name: "Caso" }).focus();
  await page.keyboard.press("Tab");
  await expect(nav.getByRole("link", { name: /^Processos/ })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/casos\/21\?aba=processos$/);
  await expect(abaAtual(page)).toHaveText(/Processos/);
  expect(errors).toEqual([]);
});

test("caso abas: cabeçalho mostra o nome dos atendidos, separados por vírgula", async ({ page }) => {
  const { errors } = await setup(page, { caso: { ...caso, sub_area: "familia",
    clientes: [atendido, { ...atendido, id: 12, nome: "Segunda Pessoa" }] } });
  await page.goto("/casos/21?aba=eventos");
  const atendidos = page.getByTestId("atendidos-detalhe");
  await expect(atendidos).toHaveText("Pessoa Teste, Segunda Pessoa");
  // Logo abaixo do número e antes de área e subárea, fixo acima das abas.
  const y = async (l) => (await l.boundingBox()).y;
  expect(await y(page.getByRole("heading", { name: "Caso #21" }))).toBeLessThan(await y(atendidos));
  expect(await y(atendidos)).toBeLessThan(await y(page.getByText("Cível · familia")));
  // Sem atendido, a linha não aparece.
  await page.route("**/api/caso/21", (r) => r.fulfill({ json: { success: true, data: { ...caso, clientes: [] } } }));
  await page.reload();
  await expect(page.getByRole("heading", { name: "Caso #21" })).toBeVisible();
  await expect(page.getByTestId("atendidos-detalhe")).toHaveCount(0);
  expect(errors).toEqual([]);
});

// --- Aba Arquivos como navegador de arquivos -------------------------------
const PDF_FALSO = Buffer.from("%PDF-1.4\n%falso\n");
const PNG_FALSO = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);
function arquivoFicticio(id, nome, extra = {}) {
  return { id, id_caso: 21, link_arquivo: `${"a".repeat(32)}_x${id}`, nome, tamanho: 1024 * id,
    criado_em: "Tue, 03 Nov 2026 12:00:00 GMT", id_criado_por: 1, criado_por: { id: 1, nome: "Admin Teste" },
    indisponivel_origem: false, ...extra };
}
const ARQUIVOS_NAVEGADOR = [
  arquivoFicticio(1, "Petição inicial.pdf", { tamanho: 421888 }),
  arquivoFicticio(2, "Procuração.pdf", { tamanho: 90112, id_criado_por: 2, criado_por: { id: 2, nome: "Outra Pessoa" } }),
  arquivoFicticio(3, "Foto do documento.png", { tamanho: 2500000 }),
  arquivoFicticio(4, "documento_antigo.doc", { indisponivel_origem: true, tamanho: null, criado_em: null,
    id_criado_por: null, criado_por: null }),
];

async function setupArquivos(page, { urole = "admin", arquivos = ARQUIVOS_NAVEGADOR, anexos = [] } = {}) {
  const contexto = await setup(page, { user: { ...user, urole }, caso: { ...caso, arquivos: structuredClone(arquivos) } });
  const chamadas = [];
  let proximoId = 100;
  await page.route(/\/api\/caso\/21\/arvore(\?.*)?$/, (route) => {
    const no = new URL(route.request().url()).searchParams.get('no') || '';
    const eventos = [...new Set(anexos.map((a) => a.id_evento))];
    const itens = no === 'eventos' ? eventos.map((id) => ({ chave: `evento:${id}`, tipo: 'dono', dono: { tipo: 'evento', id },
      rotulo: `Evento ${id}`, arquivos: anexos.filter((a) => a.id_evento === id).length, filhos: false, pode_enviar: urole !== 'colab_proj' }))
      : no === 'processos' ? [] : [{ chave: 'eventos', tipo: 'grupo', dono: null, rotulo: 'Eventos', arquivos: anexos.length, filhos: true, pode_enviar: false },
        { chave: 'processos', tipo: 'grupo', dono: null, rotulo: 'Processos', arquivos: 0, filhos: true, pode_enviar: false }];
    return route.fulfill({ json: { success: true, data: { no, itens, total: itens.length, page: 1, per_page: 50 } } });
  });
  await page.route(/\/api\/evento\/\d+\/arquivos$/, (route) => {
    const id = Number(new URL(route.request().url()).pathname.split('/')[3]);
    return route.fulfill({ json: { success: true, data: { arquivos: anexos.filter((a) => a.id_evento === id).map((a) => ({
      ...arquivoFicticio(a.id, a.nome), id_evento: id, indisponivel_origem: a.indisponivel_origem,
    })) } } });
  });
  await page.route(/\/api\/evento\/\d+\/arquivos\/\d+\/download$/, (route) => {
    const caminho = new URL(route.request().url()).pathname.replace("/api/", "");
    chamadas.push(`GET ${caminho}`);
    return route.fulfill({ body: PDF_FALSO, headers: { "content-type": "application/pdf" } });
  });
  await page.route(/\/api\/caso\/21\/(arquivos|anexos-eventos|eventos\/\d+\/arquivos)(\/.*)?(\?.*)?$/, async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    const caminho = url.pathname.replace("/api/caso/21/", "");
    chamadas.push(`${req.method()} ${caminho}${url.search}`);
    if (caminho === "anexos-eventos")
      return route.fulfill({ json: { success: true, data: { anexos } } });
    if (caminho === "arquivos/zip")
      return route.fulfill({ body: Buffer.from("PK\u0005\u0006" + "\0".repeat(18)),
        headers: { "content-type": "application/zip" } });
    if (caminho.endsWith("/download")) {
      const imagem = /arquivos\/3\/download$/.test(caminho) || caminho.startsWith("eventos/");
      return route.fulfill({ body: imagem ? PNG_FALSO : PDF_FALSO,
        headers: { "content-type": "application/octet-stream" } });
    }
    if (req.method() === "POST") {
      const corpo = req.postDataBuffer().toString("latin1");
      const nome = /filename="([^"]+)"/.exec(corpo)[1];
      const idPasta = /name="id_pasta"\r\n\r\n(\d+)/.exec(corpo)?.[1];
      const novo = arquivoFicticio(++proximoId, Buffer.from(nome, "latin1").toString("utf8"),
        { id_pasta: idPasta ? Number(idPasta) : null });
      return route.fulfill({ status: 201, json: { success: true, data: novo } });
    }
    const id = Number(caminho.split("/")[1]);
    if (req.method() === "PATCH") {
      const base = arquivos.find((a) => a.id === id);
      const corpo = req.postDataJSON();
      if ("id_pasta" in corpo)
        return route.fulfill({ json: { success: true, data: { ...base, id_pasta: corpo.id_pasta } } });
      return route.fulfill({ json: { success: true, data: { ...base, nome: `${corpo.nome}.pdf` } } });
    }
    if (req.method() === "DELETE")
      return id === 2
        ? route.fulfill({ status: 403, json: { success: false, error: { message: "Sem permissão" } } })
        : route.fulfill({ json: { success: true, data: null } });
    return route.fallback();
  });
  return { ...contexto, chamadas };
}

const linhaArquivo = (page, nome) => page.getByRole("row").filter({ hasText: nome });
const nomesNaTela = (page) =>
  page.getByTestId("navegador-arquivos").locator("[data-item]").evaluateAll((els) =>
    els.map((e) => e.querySelector("button span span").textContent.trim()));

test("arquivos: lista com colunas, ordenação, busca sem acento e grade lembrada", async ({ page }) => {
  const { errors } = await setupArquivos(page);
  await page.goto("/casos/21?aba=arquivos");
  await expect(page.getByText("Arquivos (4)")).toBeVisible();
  const peticao = linhaArquivo(page, "Petição inicial.pdf");
  await expect(peticao).toContainText("PDF");
  await expect(peticao).toContainText("412 KB");
  await expect(peticao).toContainText("03/11/2026 · Admin Teste");
  await expect(linhaArquivo(page, "documento_antigo.doc")).toContainText("Indisponível no acervo original");
  expect(await nomesNaTela(page)).toEqual(["documento_antigo.doc", "Foto do documento.png", "Petição inicial.pdf", "Procuração.pdf"]);
  // Cabeçalho ordena (tamanho começa do maior); segundo clique inverte.
  const colunaTamanho = page.getByRole("columnheader", { name: /Tamanho/ });
  await colunaTamanho.getByRole("button").click();
  await expect(colunaTamanho).toHaveAttribute("aria-sort", "descending");
  expect(await nomesNaTela(page)).toEqual(["Foto do documento.png", "Petição inicial.pdf", "Procuração.pdf", "documento_antigo.doc"]);
  await colunaTamanho.getByRole("button").click();
  expect(await nomesNaTela(page)).toEqual(["documento_antigo.doc", "Procuração.pdf", "Petição inicial.pdf", "Foto do documento.png"]);
  await page.getByRole("searchbox", { name: "Buscar arquivo" }).fill("PETICAO");
  expect(await nomesNaTela(page)).toEqual(["Petição inicial.pdf"]);
  await page.getByRole("searchbox", { name: "Buscar arquivo" }).fill("nada disso");
  await expect(page.getByText("Nenhum arquivo encontrado para “nada disso”.")).toBeVisible();
  await page.getByRole("searchbox", { name: "Buscar arquivo" }).fill("");

  await page.getByRole("button", { name: "Grade" }).click();
  await expect(page.getByRole("button", { name: "Grade" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("row")).toHaveCount(0);
  await expect(page.getByRole("group", { name: "Procuração.pdf" })).toContainText("PDF · 88 KB");
  await page.reload();
  await expect(page.getByRole("group", { name: "Procuração.pdf" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("arquivos: seleção por teclado, download em zip e exclusão em lote com relatório", async ({ page }) => {
  const { errors, chamadas } = await setupArquivos(page);
  await page.goto("/casos/21?aba=arquivos");
  await linhaArquivo(page, "Petição inicial.pdf").focus();
  await page.keyboard.press("Space");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Space");
  await expect(linhaArquivo(page, "Procuração.pdf")).toHaveAttribute("aria-selected", "true");
  const barra = page.getByTestId("barra-selecao");
  await expect(barra).toContainText("2 selecionado(s)");
  const download = page.waitForEvent("download");
  await barra.getByRole("button", { name: "Baixar (.zip)" }).click();
  expect((await download).suggestedFilename()).toBe("caso-21-arquivos.zip");
  expect(chamadas).toContain("GET arquivos/zip?ids=1,2");

  // Um só selecionado baixa o próprio arquivo, com o nome de exibição.
  await page.getByRole("checkbox", { name: "Selecionar Procuração.pdf" }).click();
  const unico = page.waitForEvent("download");
  await barra.getByRole("button", { name: "Baixar", exact: true }).click();
  expect((await unico).suggestedFilename()).toBe("Petição inicial.pdf");

  await page.getByRole("checkbox", { name: "Selecionar todos" }).click();
  await expect(barra).toContainText("4 selecionado(s)");
  await barra.getByRole("button", { name: "Excluir" }).click();
  const alerta = page.getByRole("alertdialog");
  await expect(alerta).toContainText("Excluir 4 arquivos?");
  await alerta.getByRole("button", { name: "Cancelar" }).click();
  expect(chamadas.filter((c) => c.startsWith("DELETE"))).toEqual([]);
  await barra.getByRole("button", { name: "Excluir" }).click();
  await alerta.getByRole("button", { name: "Excluir" }).click();
  // O mock recusa o 2: os outros saem, ele fica e o relatório diz.
  await expect(page.getByText("3 arquivos excluídos")).toBeVisible();
  await expect(page.getByText("1 arquivo não foi excluído")).toBeVisible();
  expect(await nomesNaTela(page)).toEqual(["Procuração.pdf"]);
  await expect(page.getByRole("navigation", { name: "Seções do caso" }).getByRole("link", { name: /^Arquivos/ }))
    .toHaveText(/Arquivos\s*1/);
  // O que falhou continua selecionado, para tentar de novo.
  await expect(barra).toContainText("1 selecionado(s)");
  expect(errors).toEqual([]);
});

test("arquivos: arrastar e soltar envia em fila com progresso e recusa tipo não aceito", async ({ page }) => {
  const { errors, chamadas } = await setupArquivos(page, { arquivos: [] });
  let liberar;
  const pendente = new Promise((r) => (liberar = r));
  await page.route("**/api/caso/21/arquivos", async (route) => {
    if (route.request().method() === "POST") await pendente;
    return route.fallback();
  });
  await page.goto("/casos/21?aba=arquivos");
  await expect(page.getByText("Arraste arquivos para cá ou use “Enviar”.")).toBeVisible();
  const dt = await page.evaluateHandle(() => {
    const d = new DataTransfer();
    d.items.add(new File(["%PDF-1.4 laudo"], "Laudo pericial.pdf", { type: "application/pdf" }));
    d.items.add(new File(["%PDF-1.4 ata"], "Ata.pdf", { type: "application/pdf" }));
    d.items.add(new File(["MZ"], "programa.exe"));
    return d;
  });
  const alvo = page.getByTestId("navegador-arquivos");
  await alvo.dispatchEvent("dragenter", { dataTransfer: dt });
  await expect(page.getByText("Solte os arquivos para enviar")).toBeVisible();
  await alvo.dispatchEvent("drop", { dataTransfer: dt });
  const envios = page.getByRole("list", { name: "Envios" });
  await expect(envios.getByRole("progressbar", { name: "Enviando Laudo pericial.pdf" })).toBeVisible();
  await expect(envios.getByRole("listitem").filter({ hasText: "Ata.pdf" })).toContainText("Na fila");
  await expect(envios.getByRole("listitem").filter({ hasText: "programa.exe" })).toContainText("Tipo não aceito");
  liberar();
  await expect(page.getByText("2 arquivos enviados")).toBeVisible();
  expect(await nomesNaTela(page)).toEqual(["Ata.pdf", "Laudo pericial.pdf"]);
  expect(chamadas.filter((c) => c.startsWith("POST"))).toHaveLength(2);
  // O erro fica até ser dispensado; o que deu certo sai da fila.
  await expect(envios.getByRole("listitem")).toHaveCount(1);
  await envios.getByRole("button", { name: "Dispensar" }).click();
  await expect(envios).toHaveCount(0);
  await expect(page.getByRole("navigation", { name: "Seções do caso" }).getByRole("link", { name: /^Arquivos/ }))
    .toHaveText(/Arquivos\s*2/);
  expect(errors).toEqual([]);
});

test("arquivos: pré-visualização de PDF e imagem, menu ⋮ e clique direito", async ({ page }) => {
  const { errors } = await setupArquivos(page);
  await page.goto("/casos/21?aba=arquivos");
  await page.getByRole("button", { name: "Petição inicial.pdf", exact: true }).click();
  const dialogo = page.getByRole("dialog", { name: "Petição inicial.pdf" });
  await expect(dialogo.locator("iframe")).toHaveAttribute("src", /^blob:/);
  await expect(dialogo.getByRole("link", { name: "Abrir em nova guia" })).toHaveAttribute("href", /^blob:/);
  await page.keyboard.press("Escape");
  await expect(dialogo).toHaveCount(0);

  await linhaArquivo(page, "Foto do documento.png").click({ button: "right" });
  await page.getByRole("menuitem", { name: "Visualizar" }).click();
  const imagem = page.getByRole("dialog", { name: "Foto do documento.png" }).locator("img");
  await expect(imagem).toBeVisible();
  await expect.poll(() => imagem.evaluate((img) => img.naturalWidth)).toBe(1);
  await page.keyboard.press("Escape");

  // Enter na linha abre a pré-visualização; indisponível não abre nem baixa.
  await linhaArquivo(page, "Procuração.pdf").focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("dialog", { name: "Procuração.pdf" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Ações de documento_antigo.doc" }).click();
  await expect(page.getByRole("menuitem", { name: "Baixar" })).toHaveCount(0);
  await expect(page.getByRole("menuitem", { name: "Excluir" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("arquivos: pasta Eventos é somente leitura e baixa pela rota do evento", async ({ page }) => {
  const anexos = [
    { id: 50, id_evento: 8, nome: "Ata da audiência.pdf", indisponivel_origem: false, evento_tipo: "audiencia",
      evento_descricao: "Conciliação", data_evento: "Tue, 10 Mar 2026 00:00:00 GMT" },
    { id: 51, id_evento: 9, nome: "foto.png", indisponivel_origem: false, evento_tipo: "documentos",
      evento_descricao: null, data_evento: "Tue, 10 Feb 2026 00:00:00 GMT" },
  ];
  const { errors, chamadas } = await setupArquivos(page, { anexos, urole: "colab_proj" });
  await page.goto("/casos/21?aba=arquivos");
  await page.getByRole("button", { name: /Eventos.*2 arquivo/ }).click();
  await expect(page.getByText("Eventos (2)")).toBeVisible();
  await page.getByRole("button", { name: /Evento 8.*1 arquivo/ }).click();
  await expect(linhaArquivo(page, "Ata da audiência.pdf")).toBeVisible();
  await expect(page.getByRole("button", { name: "Enviar", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Ações de Ata da audiência.pdf" }).click();
  await expect(page.getByRole("menuitem")).toHaveText(["Visualizar", "Baixar"]);
  const download = page.waitForEvent("download");
  await page.getByRole("menuitem", { name: "Baixar" }).click();
  expect((await download).suggestedFilename()).toBe("Ata da audiência.pdf");
  expect(chamadas).toContain("GET evento/8/arquivos/50/download");
  await page.getByTestId("navegador-arquivos").getByRole("button", { name: "Arquivos", exact: true }).click();
  await expect(page.getByText("Arquivos (4)")).toBeVisible();
  expect(errors).toEqual([]);
});

test("arquivos: renomear segue o papel e o autor; colaborador de projeto só consulta", async ({ page }) => {
  const { errors, chamadas } = await setupArquivos(page, { urole: "estag_direito" });
  await page.goto("/casos/21?aba=arquivos");
  const menu = async (nome) => {
    await page.getByRole("button", { name: `Ações de ${nome}` }).click();
    await expect(page.getByRole("menu")).toHaveCount(1);
    const itens = await page.getByRole("menuitem").allTextContents();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("menu")).toHaveCount(0);
    return itens.map((t) => t.trim());
  };
  // O estagiário (id 1) enviou a petição: renomeia; o arquivo de outro autor e o sem autor, não.
  expect(await menu("Petição inicial.pdf")).toEqual(["Visualizar", "Baixar", "Renomear"]);
  expect(await menu("Procuração.pdf")).toEqual(["Visualizar", "Baixar"]);
  expect(await menu("documento_antigo.doc")).toEqual(["Arquivo indisponível"]);
  await expect(page.getByTestId("barra-selecao")).toHaveCount(0);
  await page.getByRole("checkbox", { name: "Selecionar Petição inicial.pdf" }).click();
  await expect(page.getByTestId("barra-selecao").getByRole("button", { name: "Excluir" })).toHaveCount(0);

  await page.getByRole("button", { name: "Ações de Petição inicial.pdf" }).click();
  await page.getByRole("menuitem", { name: "Renomear" }).click();
  const campo = page.getByRole("textbox", { name: "Novo nome" });
  await expect(campo).toHaveValue("Petição inicial.pdf");
  // Só o nome vem selecionado; digitar troca o nome e mantém a extensão.
  await expect
    .poll(() => campo.evaluate((el) => [el.selectionStart, el.selectionEnd]))
    .toEqual([0, "Petição inicial".length]);
  await page.keyboard.type("Inicial assinada");
  await expect(campo).toHaveValue("Inicial assinada.pdf");
  await campo.fill("Inicial assinada");
  await page.getByRole("button", { name: "Salvar" }).click();
  await expect(page.getByText("Arquivo renomeado")).toBeVisible();
  await expect(linhaArquivo(page, "Inicial assinada.pdf")).toBeVisible();
  expect(chamadas).toContain("PATCH arquivos/1");

  await page.unrouteAll({ behavior: "ignoreErrors" });
  const colab = await setupArquivos(page, { urole: "colab_proj" });
  await page.goto("/casos/21?aba=arquivos");
  await expect(page.getByRole("button", { name: "Enviar" })).toHaveCount(0);
  expect(await menu("Petição inicial.pdf")).toEqual(["Visualizar", "Baixar"]);
  const dt = await page.evaluateHandle(() => {
    const d = new DataTransfer();
    d.items.add(new File(["%PDF-1.4"], "x.pdf", { type: "application/pdf" }));
    return d;
  });
  await page.getByTestId("navegador-arquivos").dispatchEvent("drop", { dataTransfer: dt });
  await expect(page.getByRole("list", { name: "Envios" })).toHaveCount(0);
  expect(colab.chamadas.filter((c) => !c.startsWith("GET"))).toEqual([]);
  expect([...errors, ...colab.errors]).toEqual([]);
});

test("arquivos: celular 390 px em lista e grade, sem rolagem lateral, barra de seleção visível", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const longos = [...ARQUIVOS_NAVEGADOR, arquivoFicticio(9, `${"Petição de alimentos ".repeat(8)}.pdf`)];
  const { errors } = await setupArquivos(page, { arquivos: longos });
  await page.goto("/casos/21?aba=arquivos");
  const largura = () => page.evaluate(() => document.documentElement.scrollWidth);
  expect(await largura()).toBeLessThanOrEqual(390);
  await expect(page.getByRole("columnheader", { name: /Tamanho/ })).toBeHidden();
  // A barra fica por cima do rodapé fixo do sistema, não atrás dele.
  const barraNaFrente = () => page.getByTestId("barra-selecao").evaluate((barra) => {
    const r = barra.getBoundingClientRect();
    return barra.contains(document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2));
  });
  await page.getByRole("checkbox", { name: "Selecionar Procuração.pdf" }).click();
  await expect(page.getByTestId("barra-selecao")).toBeInViewport();
  expect(await barraNaFrente()).toBe(true);
  await page.getByRole("button", { name: "Grade" }).click();
  expect(await largura()).toBeLessThanOrEqual(390);
  const caixas = await page.getByTestId("navegador-arquivos").locator("[data-item]").evaluateAll((els) =>
    els.slice(0, 2).map((e) => e.getBoundingClientRect().top));
  expect(caixas[0]).toBe(caixas[1]);
  await page.getByRole("group", { name: "Procuração.pdf" }).scrollIntoViewIfNeeded();
  await expect(page.getByTestId("barra-selecao")).toBeInViewport();
  expect(await barraNaFrente()).toBe(true);
  expect(errors).toEqual([]);
});

// --- Pastas da aba Arquivos (um nível só) ------------------------------------
async function setupPastas(page, { urole = "admin" } = {}) {
  const arquivos = ARQUIVOS_NAVEGADOR.map((a) => (a.id === 2 ? { ...a, id_pasta: 7 } : a));
  const contexto = await setupArquivos(page, { urole, arquivos });
  let pastas = [
    { id: 7, id_caso: 21, nome: "Provas", criado_em: "Tue, 03 Nov 2026 12:00:00 GMT", id_criado_por: 1 },
    { id: 8, id_caso: 21, nome: "Petições", criado_em: "Tue, 03 Nov 2026 12:00:00 GMT", id_criado_por: 1 },
  ];
  await page.route(/\/api\/caso\/21\/pastas(\/\d+)?$/, async (route) => {
    const req = route.request();
    const caminho = new URL(req.url()).pathname.replace("/api/caso/21/", "");
    contexto.chamadas.push(`${req.method()} ${caminho}${req.method() === "GET" ? "" : ` ${req.postData() ?? ""}`}`);
    if (req.method() === "GET") return route.fulfill({ json: { success: true, data: { pastas } } });
    if (req.method() === "POST") {
      const nova = { ...pastas[0], id: Math.max(...pastas.map((p) => p.id)) + 1, ...req.postDataJSON() };
      pastas = [...pastas, nova];
      return route.fulfill({ status: 201, json: { success: true, data: nova } });
    }
    const id = Number(caminho.split("/")[1]);
    pastas = pastas.filter((p) => p.id !== id);
    return route.fulfill({ json: { success: true, data: null } });
  });
  return contexto;
}

const linhaPasta = (page, nome) => page.locator(`[data-pasta="${nome}"]`);

test("pastas: criar, abrir, mover, enviar dentro e excluir só vazia", async ({ page }) => {
  const { errors, chamadas } = await setupPastas(page);
  await page.goto("/casos/21?aba=arquivos");
  await expect(linhaPasta(page, "Provas")).toContainText("1 arquivo");
  await expect(linhaPasta(page, "Petições")).toContainText("0 arquivos");
  // Pastas em ordem de nome; o arquivo da pasta não aparece na raiz.
  await expect(page.locator("[data-pasta]")).toHaveText([/Petições/, /Provas/]);
  await expect(linhaArquivo(page, "Procuração.pdf")).toHaveCount(0);

  await page.getByRole("button", { name: "Nova pasta" }).click();
  await page.getByRole("textbox", { name: "Nome da pasta" }).fill("Recursos");
  await page.getByRole("button", { name: "Criar" }).click();
  await expect(linhaPasta(page, "Recursos")).toBeVisible();
  expect(chamadas).toContain('POST pastas {"nome":"Recursos","id_pasta_pai":null}');

  await page.getByRole("button", { name: "Ações de Petição inicial.pdf" }).click();
  await page.getByRole("menuitem", { name: "Mover para…" }).click();
  await page.getByRole("dialog").getByRole("button", { name: "Provas" }).click();
  await expect(linhaArquivo(page, "Petição inicial.pdf")).toHaveCount(0);
  await expect(linhaPasta(page, "Provas")).toContainText("2 arquivos");
  expect(chamadas).toContain("PATCH arquivos/1");

  await linhaPasta(page, "Provas").getByRole("button", { name: /^Provas/ }).click();
  await expect(page.getByRole("navigation", { name: "Caminho dos arquivos" })).toBeVisible();
  await expect(linhaArquivo(page, "Procuração.pdf")).toBeVisible();
  await expect(page.getByRole("button", { name: "Nova pasta" })).toBeVisible();
  await page.getByTestId("input-envio").setInputFiles({ name: "Laudo.pdf", mimeType: "application/pdf", buffer: PDF_FALSO });
  await expect(linhaArquivo(page, "Laudo.pdf")).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Caminho dos arquivos" })).toBeVisible();

  // Volta para a raiz: a pasta cheia não oferece excluir; a vazia sai.
  await page.getByTestId("navegador-arquivos").getByRole("button", { name: "Arquivos" }).click();
  await page.getByRole("button", { name: "Ações da pasta Provas" }).click();
  await expect(page.getByRole("menuitem", { name: "Excluir (esvazie antes)" })).toBeDisabled();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Ações da pasta Petições" }).click();
  await page.getByRole("menuitem", { name: "Excluir", exact: true }).click();
  await expect(linhaPasta(page, "Petições")).toHaveCount(0);
  expect(chamadas).toContain("DELETE pastas/8 ");
  expect(chamadas.filter((c) => c.startsWith("DELETE pastas/7"))).toEqual([]);
  expect(errors).toEqual([]);
});

test("pastas: mover em lote pela barra de seleção", async ({ page }) => {
  const { errors, chamadas } = await setupPastas(page);
  await page.goto("/casos/21?aba=arquivos");
  await page.getByRole("checkbox", { name: "Selecionar Petição inicial.pdf" }).click();
  await page.getByRole("checkbox", { name: "Selecionar Foto do documento.png" }).click();
  await page.getByTestId("barra-selecao").getByRole("button", { name: "Mover" }).click();
  await expect(page.getByRole("dialog")).toContainText("Mover 2 arquivos para…");
  // Na raiz, a própria raiz não é destino.
  await expect(page.getByRole("dialog").getByRole("button", { name: "Raiz dos arquivos" })).toHaveCount(0);
  await page.getByRole("dialog").getByRole("button", { name: "Petições" }).click();
  await expect(linhaPasta(page, "Petições")).toContainText("2 arquivos");
  await expect(page.getByTestId("barra-selecao")).toHaveCount(0);
  expect(chamadas.filter((c) => c.startsWith("PATCH"))).toEqual(["PATCH arquivos/1", "PATCH arquivos/3"]);
  expect(errors).toEqual([]);
});

test("pastas: arrastar do computador para a pasta envia para ela; arrastar arquivo do caso move", async ({ page }) => {
  const { errors, chamadas } = await setupPastas(page);
  await page.goto("/casos/21?aba=arquivos");
  const peticoes = linhaPasta(page, "Petições");
  const dt = await page.evaluateHandle(() => {
    const d = new DataTransfer();
    d.items.add(new File(["%PDF-1.4 apelacao"], "Apelação.pdf", { type: "application/pdf" }));
    return d;
  });
  await page.getByTestId("navegador-arquivos").dispatchEvent("dragenter", { dataTransfer: dt });
  await expect(page.getByText("Solte aqui ou sobre uma pasta")).toBeVisible();
  await peticoes.dispatchEvent("dragover", { dataTransfer: dt });
  await expect(peticoes).toHaveClass(/ring-primary/);
  await peticoes.dispatchEvent("drop", { dataTransfer: dt });
  await expect(peticoes).toContainText("1 arquivo");
  await expect(page.getByText("Solte aqui ou sobre uma pasta")).toHaveCount(0);
  // Foi para a pasta, não para a raiz.
  await expect(linhaArquivo(page, "Apelação.pdf")).toHaveCount(0);
  expect(chamadas.filter((c) => c.startsWith("POST"))).toEqual(["POST arquivos"]);

  // Dois arquivos selecionados arrastados juntos para Provas.
  await page.getByRole("checkbox", { name: "Selecionar Petição inicial.pdf" }).click();
  await page.getByRole("checkbox", { name: "Selecionar Foto do documento.png" }).click();
  const interno = await page.evaluateHandle(() => new DataTransfer());
  await linhaArquivo(page, "Petição inicial.pdf").dispatchEvent("dragstart", { dataTransfer: interno });
  await linhaPasta(page, "Provas").dispatchEvent("dragover", { dataTransfer: interno });
  await linhaPasta(page, "Provas").dispatchEvent("drop", { dataTransfer: interno });
  await expect(linhaPasta(page, "Provas")).toContainText("3 arquivos");
  expect(chamadas.filter((c) => c.startsWith("PATCH"))).toEqual(["PATCH arquivos/1", "PATCH arquivos/3"]);
  expect(errors).toEqual([]);
});

for (const [urole, cria, gere] of [["estag_direito", true, false], ["colab_proj", false, false]]) {
  test(`pastas: ${urole} ${cria ? "cria pasta, mas não renomeia nem exclui" : "só consulta"}`, async ({ page }) => {
    const { errors } = await setupPastas(page, { urole });
    await page.goto("/casos/21?aba=arquivos");
    await expect(linhaPasta(page, "Provas")).toBeVisible();
    await expect(page.getByRole("button", { name: "Nova pasta" })).toHaveCount(cria ? 1 : 0);
    await expect(page.getByRole("button", { name: "Ações da pasta Provas" })).toHaveCount(gere ? 1 : 0);
    // Procuração.pdf é de outro autor: sem "Mover para…".
    await linhaPasta(page, "Provas").getByRole("button", { name: /^Provas/ }).click();
    await page.getByRole("button", { name: "Ações de Procuração.pdf" }).click();
    await expect(page.getByRole("menuitem", { name: "Baixar" })).toBeVisible();
    await expect(page.getByRole("menuitem", { name: "Mover para…" })).toHaveCount(0);
    expect(errors).toEqual([]);
  });
}

test("antivirus: evento: salva antes de enviar pela rota genérica e repete só os anexos pendentes", async ({ page }) => {
  const { errors } = await setup(page);
  let criados = 0;
  const arquivos = [];
  let falhar = true;
  await page.route("**/api/caso/21/eventos", (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    criados++;
    expect(route.request().postData()).not.toContain('filename=');
    return route.fulfill({ status: 201, json: { success: true, data: { id: 75 } } });
  });
  await page.route("**/api/evento/75/arquivos", (route) => {
    expect(criados).toBe(1);
    const corpo = route.request().postDataBuffer().toString();
    const nome = /filename="([^"]+)"/.exec(corpo)[1];
    arquivos.push(nome);
    if (nome === 'segundo.pdf' && falhar) {
      falhar = false;
      return route.fulfill({ status: 503, json: { success: false, error: { message: 'Falha temporária' } } });
    }
    return route.fulfill({ status: 201, json: { success: true, data: { id: arquivos.length, nome } } });
  });
  await page.addInitScript(() => localStorage.setItem('gl:rascunho:v1:ENS:1:/casos/21#evento:novo', JSON.stringify({
    dados: { tipo: 'reuniao', data_evento: '2026-12-10', descricao: 'Evento com anexos' }, salvoEm: Date.now()
  })));
  await page.goto('/casos/21');
  const dialogo = page.getByRole('dialog');
  await dialogo.locator('input[name=arquivos]').setInputFiles([
    { name: 'primeiro.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-primeiro') },
    { name: 'segundo.pdf', mimeType: 'application/pdf', buffer: Buffer.from('%PDF-segundo') }
  ]);
  await dialogo.getByRole('button', { name: 'Criar Evento' }).click();
  await expect(page.getByText('Evento salvo. Falha temporária')).toBeVisible();
  await expect(dialogo.locator('input[name=arquivos]')).toHaveValue('');
  await expect(dialogo.getByText('Anexos pendentes: segundo.pdf')).toBeVisible();
  await dialogo.getByRole('button', { name: 'Tentar enviar anexos' }).click();
  await expect(dialogo).toHaveCount(0);
  expect(criados).toBe(1);
  expect(arquivos).toEqual(['primeiro.pdf', 'segundo.pdf', 'segundo.pdf']);
  expect(errors).toEqual([]);
});

test("pastas: cria subpasta, mantém caminho na URL e envia no destino", async ({ page }) => {
  const { errors, chamadas } = await setupPastas(page);
  await page.goto("/casos/21?aba=arquivos");
  await linhaPasta(page, "Provas").getByRole("button", { name: /^Provas/ }).click();
  await page.getByRole("button", { name: "Nova pasta" }).click();
  await page.getByRole("textbox", { name: "Nome da pasta" }).fill("Documentos");
  await page.getByRole("button", { name: "Criar" }).click();
  await expect(linhaPasta(page, "Documentos")).toBeVisible();
  expect(chamadas).toContain('POST pastas {"nome":"Documentos","id_pasta_pai":7}');
  await linhaPasta(page, "Documentos").getByRole("button", { name: /^Documentos/ }).click();
  const trilha = page.getByRole("navigation", { name: "Caminho dos arquivos" });
  await expect(trilha).toContainText("Provas");
  await expect(trilha).toContainText("Documentos");
  await expect.poll(() => JSON.parse(new URL(page.url()).searchParams.get("caminho")).at(-1).id).toBe(9);
  await page.reload();
  await expect(trilha).toContainText("Documentos");
  await page.getByTestId("input-envio").setInputFiles({ name: "Na subpasta.pdf", mimeType: "application/pdf", buffer: PDF_FALSO });
  await expect(linhaArquivo(page, "Na subpasta.pdf")).toBeVisible();
  await trilha.getByRole("button", { name: "Provas", exact: true }).click();
  await expect(linhaPasta(page, "Documentos")).toContainText("1 arquivo");
  await expect(linhaArquivo(page, "Na subpasta.pdf")).toHaveCount(0);
  await page.goBack();
  await expect(linhaArquivo(page, "Na subpasta.pdf")).toBeVisible();
  expect(errors).toEqual([]);
});


test("árvore: upload conserva dono ao navegar com arquivos na fila", async ({ page }) => {
  const { errors } = await setupPastas(page);
  const enviados = [];
  const arquivos = [];
  let liberar;
  const espera = new Promise((resolve) => { liberar = resolve; });
  await page.route(/\/api\/caso\/21\/arvore(\?.*)?$/, (route) => {
    const no = new URL(route.request().url()).searchParams.get('no') || '';
    const itens = no === 'processos'
      ? [{ chave: 'processo:37', tipo: 'dono', dono: { tipo: 'processo', id: 37 }, rotulo: 'Processo fictício', arquivos: arquivos.length, filhos: true, pode_enviar: true }]
      : [{ chave: 'processos', tipo: 'grupo', dono: null, rotulo: 'Processos', arquivos: arquivos.length, filhos: true, pode_enviar: false }];
    return route.fulfill({ json: { success: true, data: { no, itens, total: itens.length, page: 1, per_page: 50 } } });
  });
  await page.route('**/api/processos/37/pastas', (route) => route.fulfill({ json: { success: true, data: { pastas: [] } } }));
  await page.route('**/api/processos/37/arquivos', async (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { success: true, data: { arquivos } } });
    const nome = /filename="([^"]+)"/.exec(route.request().postDataBuffer().toString())[1];
    enviados.push({ nome, url: route.request().url() });
    await espera;
    const arquivo = { ...arquivoFicticio(200 + arquivos.length, nome), id_processo: 37, id_pasta: null };
    arquivos.push(arquivo);
    return route.fulfill({ status: 201, json: { success: true, data: arquivo } });
  });
  await page.goto('/casos/21?aba=arquivos');
  await page.getByRole('button', { name: /Processos.*0 arquivo/ }).click();
  await page.getByRole('button', { name: /Processo fictício.*0 arquivo/ }).click();
  await page.getByTestId('input-envio').setInputFiles([
    { name: 'primeiro.pdf', mimeType: 'application/pdf', buffer: PDF_FALSO },
    { name: 'segundo.pdf', mimeType: 'application/pdf', buffer: PDF_FALSO },
  ]);
  await expect.poll(() => enviados.length).toBe(1);
  await page.getByRole('navigation', { name: 'Caminho dos arquivos' }).getByRole('button', { name: 'Arquivos', exact: true }).click();
  await expect(page.getByRole('list', { name: 'Envios' })).toContainText('Processo fictício');
  liberar();
  await expect.poll(() => enviados.length).toBe(2);
  await expect(page.getByRole('list', { name: 'Envios' })).toHaveCount(0);
  expect(enviados.every((e) => e.url.endsWith('/api/processos/37/arquivos'))).toBe(true);
  await expect(linhaArquivo(page, 'primeiro.pdf')).toHaveCount(0);
  await page.getByRole('button', { name: /Processos.*arquivo/ }).click();
  await page.getByRole('button', { name: /Processo fictício.*arquivo/ }).click();
  await expect(linhaArquivo(page, 'primeiro.pdf')).toBeVisible();
  await expect(linhaArquivo(page, 'segundo.pdf')).toBeVisible();
  expect(errors).toEqual([]);
});

for (const tela of [
  { rota: '/plantao/orientacoes-juridicas/41', base: 'orientacao_juridica/41', principal: 'Orientação' },
  { rota: '/processos/51', base: 'processos/51', principal: 'Processo' },
  { rota: '/plantao/atendidos-assistidos/11', base: 'atendido/11', principal: 'Atendido' },
]) {
  test(`aba Arquivos de ${tela.principal}: navega e mantém envio ao trocar de aba`, async ({ page }) => {
    const { errors } = tela.principal === 'Processo' ? await setupProcesso(page) : await setup(page);
    const arquivos = [];
    let iniciou = false;
    let liberar;
    const espera = new Promise((resolve) => { liberar = resolve; });
    await page.route(`**/api/${tela.base}/pastas`, (route) => route.fulfill({ json: { success: true, data: { pastas: [] } } }));
    await page.route(`**/api/${tela.base}/arquivos`, async (route) => {
      if (route.request().method() === 'GET') return route.fulfill({ json: { success: true, data: { arquivos } } });
      iniciou = true;
      await espera;
      const arquivo = arquivoFicticio(301, 'Documento.pdf');
      arquivos.push(arquivo);
      return route.fulfill({ status: 201, json: { success: true, data: arquivo } });
    });
    if (tela.principal === 'Atendido') await page.route('**/api/atendido/11/arvore?*', (route) => route.fulfill({ json: { success: true, data: {
      no: '', itens: [{ chave: 'atendido:11', tipo: 'dono', dono: { tipo: 'atendido', id: 11 }, rotulo: 'Documentos pessoais', arquivos: arquivos.length, filhos: true, pode_enviar: true }], total: 1, page: 1, per_page: 50,
    } } }));
    await page.goto(tela.rota);
    await page.getByRole('link', { name: 'Arquivos', exact: true }).click();
    if (tela.principal === 'Atendido') await page.getByRole('button', { name: /Documentos pessoais.*arquivo/ }).click();
    await expect(page).toHaveURL(/aba=arquivos/);
    await expect(page.getByTestId('navegador-arquivos')).toBeVisible();
    await page.getByTestId('input-envio').setInputFiles({ name: 'Documento.pdf', mimeType: 'application/pdf', buffer: PDF_FALSO });
    await expect.poll(() => iniciou).toBe(true);
    await page.getByRole('link', { name: tela.principal, exact: true }).click();
    await expect(page.getByTestId('navegador-arquivos')).toHaveCount(0);
    liberar();
    await expect.poll(() => arquivos.length).toBe(1);
    await page.getByRole('link', { name: 'Arquivos', exact: true }).click();
    await expect(linhaArquivo(page, 'Documento.pdf')).toBeVisible();
    await page.reload();
    await expect(linhaArquivo(page, 'Documento.pdf')).toBeVisible();
    expect(errors).toEqual([]);
  });
}


test("árvore do atendido: abre caso e envia no processo vinculado", async ({ page }) => {
  const { errors } = await setupArquivos(page);
  let enviado = false;
  const arquivos = [];
  await page.route('**/api/atendido/11/arvore?*', (route) => {
    const no = new URL(route.request().url()).searchParams.get('no') || '';
    const itens = no === 'casos'
      ? [{ chave: 'caso:21', tipo: 'dono', dono: { tipo: 'caso', id: 21 }, rotulo: 'Caso 21', arquivos: 4, filhos: true, pode_enviar: true }]
      : [{ chave: 'casos', tipo: 'grupo', dono: null, rotulo: 'Casos', arquivos: 4, filhos: true, pode_enviar: false }];
    return route.fulfill({ json: { success: true, data: { no, itens, total: 1, page: 1, per_page: 50 } } });
  });
  await page.route('**/api/caso/21/arvore?*', (route) => {
    const no = new URL(route.request().url()).searchParams.get('no') || '';
    const itens = no === 'processos'
      ? [{ chave: 'processo:37', tipo: 'dono', dono: { tipo: 'processo', id: 37 }, rotulo: 'Processo vinculado', arquivos: arquivos.length, filhos: true, pode_enviar: true }]
      : [{ chave: 'processos', tipo: 'grupo', dono: null, rotulo: 'Processos', arquivos: arquivos.length, filhos: true, pode_enviar: false }];
    return route.fulfill({ json: { success: true, data: { no, itens, total: 1, page: 1, per_page: 50 } } });
  });
  await page.route('**/api/caso/21/arquivos', (route) => route.fulfill({ json: { success: true, data: { arquivos: ARQUIVOS_NAVEGADOR } } }));
  for (const base of ['caso/21', 'processos/37']) await page.route(`**/api/${base}/pastas`, (route) => route.fulfill({ json: { success: true, data: { pastas: [] } } }));
  await page.route('**/api/processos/37/arquivos', (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: { success: true, data: { arquivos } } });
    enviado = true;
    const arquivo = { ...arquivoFicticio(401, 'Processo.pdf'), id_processo: 37 };
    arquivos.push(arquivo);
    return route.fulfill({ status: 201, json: { success: true, data: arquivo } });
  });
  await page.goto('/plantao/atendidos-assistidos/11?aba=arquivos');
  await expect(page.getByRole('button', { name: 'Enviar', exact: true })).toHaveCount(0);
  await page.getByRole('button', { name: /Casos.*4 arquivo/ }).click();
  await page.getByRole('button', { name: /Caso 21.*4 arquivo/ }).click();
  await page.getByRole('button', { name: /Processos.*0 arquivo/ }).click();
  await page.getByRole('button', { name: /Processo vinculado.*0 arquivo/ }).click();
  await page.getByTestId('input-envio').setInputFiles({ name: 'Processo.pdf', mimeType: 'application/pdf', buffer: PDF_FALSO });
  await expect(linhaArquivo(page, 'Processo.pdf')).toBeVisible();
  expect(enviado).toBe(true);
  await page.reload();
  await expect(linhaArquivo(page, 'Processo.pdf')).toBeVisible();
  expect(errors).toEqual([]);
});

for (const urole of ["estag_direito", "colab_ext"]) {
  test(`árvore do atendido: ${urole} não vê grupo de processos sem acesso`, async ({ page }) => {
    const { errors } = await setupArquivos(page, { urole, arquivos: [] });
    await page.route('**/api/atendido/11/arvore?*', (route) => {
      const no = new URL(route.request().url()).searchParams.get('no') || '';
      const itens = no === 'casos'
        ? [{ chave: 'caso:21', tipo: 'dono', dono: { tipo: 'caso', id: 21 }, rotulo: 'Caso 21', arquivos: 0, filhos: true, pode_enviar: true }]
        : [{ chave: 'casos', tipo: 'grupo', dono: null, rotulo: 'Casos', arquivos: 0, filhos: true, pode_enviar: false }];
      return route.fulfill({ json: { success: true, data: { no, itens, total: 1, page: 1, per_page: 50 } } });
    });
    await page.route('**/api/caso/21/arvore?*', route => route.fulfill({ json: { success: true, data: {
      no: '', itens: [{ chave: 'eventos', tipo: 'grupo', dono: null, rotulo: 'Eventos', arquivos: 0, filhos: true, pode_enviar: false }], total: 1, page: 1, per_page: 50
    } } }));
    await page.route('**/api/caso/21/pastas', route => route.fulfill({ json: { success: true, data: { pastas: [] } } }));
    await page.goto('/plantao/atendidos-assistidos/11?aba=arquivos');
    await expect(page.getByRole('button', { name: /Processos sem caso/ })).toHaveCount(0);
    await page.getByRole('button', { name: /Casos.*0 arquivo/ }).click();
    await page.getByRole('button', { name: /Caso 21.*0 arquivo/ }).click();
    await expect(page.getByRole('button', { name: /Eventos.*0 arquivo/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /Processos.*arquivo/ })).toHaveCount(0);
    await page.reload();
    await expect(page.getByRole('button', { name: /Eventos.*0 arquivo/ })).toBeVisible();
    await expect(page.getByRole('button', { name: /Processos.*arquivo/ })).toHaveCount(0);
    expect(errors).toEqual([]);
  });
}

test("evento: exclui anexo na edição sem submeter o formulário", async ({ page }) => {
  const { errors } = await setup(page);
  const evento = { id: 7, id_caso: 21, tipo: "reuniao", descricao: "Reunião",
    data_evento: "2026-12-10", data_criacao: "2026-12-01", id_criado_por: 1,
    status: true, origem: "manual", arquivos: [{ id: 90, nome: "Ata.pdf", id_criado_por: 1 }] };
  const escritas = [];
  await page.route("**/api/caso/21/eventos/7", (route) => {
    if (route.request().method() !== "GET") escritas.push(route.request().method());
    return route.fulfill({ json: { success: true, data: evento } });
  });
  await page.route("**/api/evento/7/arquivos/90", (route) => {
    escritas.push(route.request().method());
    evento.arquivos = [];
    return route.fulfill({ json: { success: true, data: null } });
  });
  await page.goto("/casos/21/eventos/7/editar");
  await page.getByRole("button", { name: "Excluir", exact: true }).click();
  const dialogo = page.getByRole("alertdialog");
  await expect(dialogo).toBeVisible();
  await expect(page).toHaveURL(/\/eventos\/7\/editar$/);
  expect(escritas).toEqual([]);
  await dialogo.getByRole("button", { name: "Cancelar", exact: true }).click();
  await expect(dialogo).toHaveCount(0);
  await expect(page.getByText("Ata.pdf", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Excluir", exact: true }).click();
  await dialogo.getByRole("button", { name: "Excluir", exact: true }).click();
  await expect(page.getByText("Ata.pdf", { exact: true })).toHaveCount(0);
  await expect(page).toHaveURL(/\/eventos\/7\/editar$/);
  await page.reload();
  await expect(page.getByText("Nenhum anexo.")).toBeVisible();
  expect(escritas).toEqual(["DELETE"]);
  expect(errors).toEqual([]);
});


test("pastas: conta arquivos descendentes e bloqueia excluir ancestral", async ({ page }) => {
  const { errors, chamadas } = await setupArquivos(page, { arquivos: [arquivoFicticio(90, "Descendente.pdf", { id_pasta: 10 })] });
  const pastas = [
    { id: 7, nome: "Avó", id_pasta_pai: null },
    { id: 8, nome: "Mãe", id_pasta_pai: 7 },
    { id: 10, nome: "Filha", id_pasta_pai: 8 },
    { id: 11, nome: "Vazia", id_pasta_pai: null }
  ];
  await page.route("**/api/caso/21/pastas", (route) => route.fulfill({ json: { success: true, data: { pastas } } }));
  await page.goto("/casos/21?aba=arquivos");
  await expect(linhaPasta(page, "Avó")).toContainText("1 arquivo");
  await expect(linhaPasta(page, "Vazia")).toContainText("0 arquivos");
  await page.getByRole("button", { name: "Ações da pasta Avó" }).click();
  await expect(page.getByRole("menuitem", { name: "Excluir (esvazie antes)" })).toBeDisabled();
  await page.keyboard.press("Escape");
  await linhaPasta(page, "Avó").getByRole("button", { name: /^Avó/ }).click();
  await expect(linhaPasta(page, "Mãe")).toContainText("1 arquivo");
  await page.getByRole("button", { name: "Ações da pasta Mãe" }).click();
  await expect(page.getByRole("menuitem", { name: "Excluir (esvazie antes)" })).toBeDisabled();
  expect(chamadas.filter(c => c.startsWith("DELETE"))).toEqual([]);
  expect(errors).toEqual([]);
});

for (const urole of ["estag_direito", "colab_ext"]) {
  test(`caso processos: ${urole} sem participação não recebe lista nem contador`, async ({ page }) => {
    const { errors } = await setup(page, { user: { ...user, urole }, caso: { ...caso, processos: [] } });
    await page.route(/\/api\/caso\/21\/processos(\?.*)?$/, route =>
      route.fulfill({ json: { success: true, data: { items: [], total: 0, total_pages: 0, page: 1, per_page: 10 } } }));
    await page.goto('/casos/21?aba=processos');
    const aba = page.getByRole('navigation', { name: 'Seções do caso' }).getByRole('link', { name: /^Processos/ });
    await expect(aba).toHaveText(/Processos\s*0/);
    await expect(page.getByRole('link', { name: /0001002/ })).toHaveCount(0);
    await expect(page.getByText('Nenhum processo', { exact: false })).toBeVisible();
    expect(errors).toEqual([]);
  });
}

test("arquivos: lista a 768 px mantém rolagem na tabela e ações acessíveis", async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 1024 });
  const nome = "curto.pdf";
  const { errors } = await setupArquivos(page, { arquivos: [arquivoFicticio(90, nome, {
    criado_por: { id: 1, nome: "Administrador responsável pelo atendimento de demonstração" }
  })] });
  await page.goto("/casos/21?aba=arquivos");
  const sidebar=page.locator('[data-slot="sidebar"]');
  if (await sidebar.getAttribute('data-state') === 'collapsed') await page.getByRole('button', {name:'Toggle Sidebar',exact:true}).first().click();
  await expect(sidebar).toHaveAttribute('data-state','expanded');
  await expect(linhaArquivo(page, nome)).toBeVisible();
  expect(await linhaArquivo(page,nome).getByTestId('nome-arquivo-lista').evaluate(el=>el.getBoundingClientRect().width)).toBeGreaterThanOrEqual(256);
  expect(await linhaArquivo(page,nome).getByText(nome,{exact:true}).evaluate(el=>el.getBoundingClientRect().height)).toBeLessThan(30);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(768);
  const tabela = page.getByTestId("rolagem-tabela-arquivos");
  await expect(tabela).toBeVisible();
  expect(await tabela.evaluate(el => el.scrollWidth > el.clientWidth)).toBe(true);
  await page.getByRole("button", { name: "Ações de " + nome }).click();
  await expect(page.getByRole("menuitem", { name: "Baixar", exact: true })).toBeVisible();
  expect(await tabela.evaluate(el => el.scrollLeft)).toBeGreaterThan(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(768);
  expect(await page.evaluate(() => window.scrollX)).toBe(0);
  expect(errors).toEqual([]);
});

test("office: inputs e mensagens de anexos incluem planilhas e apresentações", async ({ page }) => {
  const { errors } = await setupArquivos(page);
  const extensoes = ['.xls', '.xlsx', '.ods', '.pptx', '.odp'];
  const conferir = async input => {
    const aceitas = (await input.getAttribute('accept')).split(',');
    for (const ext of extensoes) expect(aceitas).toContain(ext);
    for (const ext of ['.zip', '.xlsm', '.docm', '.pptm']) expect(aceitas).not.toContain(ext);
  };
  await page.goto('/casos/21?aba=arquivos');
  await conferir(page.getByTestId('input-envio'));
  await page.getByTestId('input-envio').setInputFiles({name:'macro.xlsm',mimeType:'application/octet-stream',buffer:Buffer.from('PK')});
  const mensagem = page.getByText(/Tipo não aceito\. Aceitos:/);
  await expect(mensagem).toBeVisible();
  for (const ext of extensoes) await expect(mensagem).toContainText(ext);
  await page.goto('/casos/21?aba=eventos');
  await page.getByRole('button', {name:'Novo Evento',exact:true}).click();
  await conferir(page.getByRole('dialog').locator('input[name=arquivos]'));
  await page.route('**/api/caso/21/eventos/7', route => route.fulfill({json:{success:true,data:{
    id:7,id_caso:21,tipo:'reuniao',descricao:'Reunião',arquivos:[],data_evento:'2026-12-10',status:true,id_criado_por:1,origem:'manual'
  }}}));
  await page.goto('/casos/21/eventos/7/editar');
  await conferir(page.locator('input[name=arquivos]'));
  expect(errors).toEqual([]);
});

test('arquivos gerais: criação e substituição mostram tipos e recusam extensão proibida', async ({ page }) => {
  const { errors } = await setup(page);
  await page.route('**/api/arquivo/91', route => route.fulfill({json:{success:true,data:{
    id:91,titulo:'Regimento',descricao:'',nome:'regimento.pdf',criado_por:{id:1,nome:'Admin'}
  }}}));
  for (const tela of ['/arquivos/cadastrar-arquivo','/arquivos/91/editar']) {
    await page.goto(tela);
    const input=page.locator('#arquivo-file');
    const aceitas=(await input.getAttribute('accept')).split(',');
    for (const ext of ['.pdf','.xls','.xlsx','.ods','.pptx','.odp']) expect(aceitas).toContain(ext);
    for (const ext of ['.exe','.zip','.xlsm','.docm','.pptm']) expect(aceitas).not.toContain(ext);
    await expect(page.getByText(/Tipos aceitos:/)).toBeVisible();
    await page.locator('#arquivo-titulo').fill('Arquivo de teste');
    await input.setInputFiles({name:'programa.exe',mimeType:'application/octet-stream',buffer:Buffer.from('MZ')});
    await page.getByRole('button',{name:tela.includes('editar')?'Salvar':'Cadastrar',exact:true}).click();
    await expect(page.getByText(/Tipo não aceito\. Aceitos:/)).toBeVisible();
    expect(new URL(page.url()).pathname).toBe(tela);
  }
  expect(errors).toEqual([]);
});

for (const [code, message, status] of [
  ['ARQUIVO_AMEACA_DETECTADA', 'O arquivo foi recusado porque a verificação de segurança detectou uma ameaça.', 422],
  ['ARQUIVO_NAO_VERIFICAVEL', 'Não foi possível verificar todo o conteúdo deste arquivo.', 422],
  ['VERIFICACAO_INDISPONIVEL', 'A verificação de segurança está temporariamente indisponível.', 503],
]) {
  test(`antivirus: aguarda resposta e apresenta ${code}`, async ({ page }) => {
    await setupArquivos(page, { arquivos: [] });
    // A interceptação Playwright retém também os eventos de upload do Chromium.
    // Controle explicitamente 50% e 100% sem liberar a resposta da API.
    await page.addInitScript(() => {
      const send = XMLHttpRequest.prototype.send;
      XMLHttpRequest.prototype.send = function(body) {
        window.uploadUnderTest = this.upload;
        return send.call(this, body);
      };
    });
    let release;
    const wait = new Promise(resolve => { release = resolve; });
    await page.route('**/api/caso/21/arquivos', async route => {
      if (route.request().method() !== 'POST') return route.fallback();
      await wait;
      await route.fulfill({ status, json: { success: false, error: { code, message } } });
    });
    await page.goto('/casos/21?aba=arquivos');
    await expect(page.getByText('Os arquivos são verificados por antivírus antes de serem salvos.')).toBeVisible();
    await page.getByTestId('input-envio').setInputFiles({name:'sintetico.txt',mimeType:'text/plain',buffer:Buffer.from('teste')});
    await expect.poll(() => page.evaluate(() => Boolean(window.uploadUnderTest))).toBe(true);
    await page.evaluate(() => window.uploadUnderTest.dispatchEvent(new ProgressEvent('progress', {lengthComputable:true,loaded:5,total:10})));
    await expect(page.locator('progress')).toHaveAttribute('value', '0.5');
    await page.evaluate(() => window.uploadUnderTest.dispatchEvent(new ProgressEvent('progress', {lengthComputable:true,loaded:10,total:10})));
    await expect(page.getByText('Verificando antivírus…')).toBeVisible();
    await expect(page.locator('progress')).not.toHaveAttribute('value');
    await expect(page.getByText('Arquivo enviado', {exact:true})).toHaveCount(0);
    release();
    await expect(page.getByRole('alert').filter({hasText:message})).toBeVisible();
    await expect(page.getByText('Verificando antivírus…')).toHaveCount(0);
  });
}

test('antivirus: Sobre preserva página com status disponível ou indisponível', async ({page}) => {
  await setup(page);
  await page.route('**/api/antivirus/status', route => route.fulfill({json:{success:true,data:{
    disponivel:true,engine:'1.5.5',base:'12345',atualizado_em:'2026-12-09T08:00:00+00:00',desatualizado:false
  }}}));
  await page.goto('/sobre');
  await expect(page.getByText('ClamAV: 1.5.5')).toBeVisible();
  await expect(page.getByText(/Data da última atualização das assinaturas:.*2026/)).toBeVisible();
  await page.route('**/api/antivirus/status', route => route.abort());
  await page.reload();
  await expect(page.getByText('ClamAV: indisponível')).toBeVisible();
  await expect(page.getByRole('heading', {name:'Sobre',exact:true})).toBeVisible();
});

test('antivirus: substituição mostra espera, preservação e libera nova tentativa', async ({page}, info) => {
  await setup(page);
  let tentativas = 0;
  let release;
  const wait = new Promise(resolve => { release=resolve; });
  await page.route('**/api/arquivo/91', async route => {
    if (route.request().method() === 'GET') return route.fulfill({json:{success:true,data:{
      id:91,titulo:'Sintetico',descricao:'',nome:'original.txt'
    }}});
    tentativas++;
    await wait;
    return route.fulfill({status:422,json:{success:false,error:{code:'ARQUIVO_AMEACA_DETECTADA',
      message:'O arquivo foi recusado porque a verificação de segurança detectou uma ameaça. O arquivo original foi mantido.'}}});
  });
  await page.goto('/arquivos/91/editar');
  const path = info.outputPath('substituto.txt');
  require('node:fs').writeFileSync(path, 'teste');
  await page.locator('#arquivo-file').setInputFiles(path);
  await page.getByRole('button',{name:'Salvar',exact:true}).click();
  await expect(page.getByRole('button',{name:'Verificando antivírus…'})).toBeDisabled();
  release();
  await expect(page.getByText(/O arquivo original foi mantido\./)).toBeVisible();
  await expect(page.getByRole('button',{name:'Salvar',exact:true})).toBeEnabled();
  await expect(page.locator('#arquivo-file')).toHaveValue('');
  await page.locator('#arquivo-file').setInputFiles(path);
  await page.getByRole('button',{name:'Salvar',exact:true}).click();
  await expect.poll(() => tentativas).toBe(2);
  await expect(page.locator('#arquivo-file')).toHaveValue('');
});

for (const status of [422, 503]) {
  test(`antivirus: Substituir reenvia o mesmo caminho depois de ${status}`, async ({ page }, info) => {
    await setupArquivos(page, { arquivos: [arquivoFicticio(90, 'original.pdf')] });
    const path = info.outputPath('mesmo.pdf');
    require('node:fs').writeFileSync(path, PDF_FALSO);
    let tentativas = 0;
    await page.route('**/api/caso/21/arquivos/90', route => {
      if (route.request().method() !== 'PUT') return route.fallback();
      tentativas++;
      if (tentativas === 1) return route.fulfill({status,json:{success:false,error:{
        code:status===503?'VERIFICACAO_INDISPONIVEL':'ARQUIVO_AMEACA_DETECTADA',
        message:'Recusa sintética. O arquivo original foi mantido.'
      }}});
      return route.fulfill({json:{success:true,data:arquivoFicticio(90, 'mesmo.pdf')}});
    });
    await page.goto('/casos/21?aba=arquivos');
    for (let tentativa=1; tentativa<=3; tentativa++) {
      await page.getByRole('button', {name:`Ações de ${tentativa<=2?'original':'mesmo'}.pdf`}).click();
      const chooser = page.waitForEvent('filechooser');
      await page.getByRole('menuitem', {name:'Substituir',exact:true}).click();
      await (await chooser).setFiles(path);
      await expect.poll(() => tentativas).toBe(tentativa);
      await expect(page.getByTestId('input-substituir')).toHaveValue('');
      await expect(page.getByText('Verificando antivírus…')).toHaveCount(0);
      if(tentativa===1) await expect(page.getByText('Recusa sintética. O arquivo original foi mantido.')).toBeVisible();
      else await expect(linhaArquivo(page,'mesmo.pdf')).toBeVisible();
    }
  });
}

test('antivirus: Documentos pessoais preserva upload quando chegam GETs antigos', async ({page}) => {
  await setup(page);
  const antigo=arquivoFicticio(80,'preexistente.pdf');
  const novo=arquivoFicticio(81,'novo.png');
  let arquivos=[antigo];
  const retidas=[];
  let consultas=0;
  let liberarNova;
  const novaEspera=new Promise(resolve=>{liberarNova=resolve;});
  await page.route('**/api/atendido/11/arvore?*', route=>route.fulfill({json:{success:true,data:{
    no:'',itens:[{chave:'atendido:11',tipo:'dono',dono:{tipo:'atendido',id:11},rotulo:'Documentos pessoais',arquivos:1,filhos:true,pode_enviar:true}],total:1,page:1,per_page:50
  }}}));
  await page.route('**/api/atendido/11/pastas', route=>route.fulfill({json:{success:true,data:{pastas:[]}}}));
  await page.route('**/api/atendido/11/arquivos', async route=>{
    if(route.request().method()==='POST') {
      arquivos=[antigo,novo];
      return route.fulfill({status:201,json:{success:true,data:novo}});
    }
    consultas++;
    const fotografia=[...arquivos];
    if(consultas<=2) await new Promise(resolve=>retidas.push(resolve));
    else await novaEspera;
    await route.fulfill({json:{success:true,data:{arquivos:fotografia}}});
  });
  await page.goto('/plantao/atendidos-assistidos/11?aba=arquivos');
  await page.getByRole('button',{name:/Documentos pessoais.*arquivo/}).click();
  await expect.poll(()=>retidas.length).toBe(1);
  // Outra navegação cria a segunda fotografia anterior ao upload.
  await page.getByRole('navigation',{name:'Caminho dos arquivos'}).getByRole('button',{name:'Arquivos',exact:true}).click();
  await page.getByRole('button',{name:/Documentos pessoais.*arquivo/}).click();
  await expect.poll(()=>retidas.length).toBe(2);
  await page.getByTestId('input-envio').setInputFiles({name:'novo.png',mimeType:'image/png',buffer:PNG_FALSO});
  await expect(linhaArquivo(page,'novo.png')).toBeVisible();
  retidas[1]();
  await expect.poll(()=>consultas).toBe(3);
  // A resposta velha não pode apagar o confirmado nem por um instante enquanto
  // o GET novo é retido; depois ele reconcilia os arquivos preexistentes.
  await expect(linhaArquivo(page,'novo.png')).toBeVisible();
  retidas[0]();
  await expect(linhaArquivo(page,'novo.png')).toBeVisible();
  liberarNova();
  await expect(linhaArquivo(page,'preexistente.pdf')).toBeVisible();
  await expect(linhaArquivo(page,'novo.png')).toBeVisible();
});

test('antivirus: editar evento limpa seleção e repete apenas pendentes', async ({page}) => {
  await setup(page);
  const evento = {id:7,id_caso:21,tipo:'reuniao',descricao:'Reunião',arquivos:[],data_evento:'2026-12-10',status:true,id_criado_por:1,origem:'manual'};
  await page.route('**/api/caso/21/eventos/7', route => route.fulfill({json:{success:true,data:evento}}));
  const enviados = [];
  await page.route('**/api/evento/7/arquivos', route => {
    const nome = /filename="([^"]+)"/.exec(route.request().postDataBuffer().toString())[1];
    enviados.push(nome);
    if (enviados.length === 2) return route.fulfill({status:422,json:{success:false,error:{message:'Anexo recusado'}}});
    return route.fulfill({status:201,json:{success:true,data:{id:enviados.length,nome}}});
  });
  await page.goto('/casos/21/eventos/7/editar');
  await page.locator('input[name=arquivos]').setInputFiles([
    {name:'primeiro.pdf',mimeType:'application/pdf',buffer:PDF_FALSO},
    {name:'segundo.pdf',mimeType:'application/pdf',buffer:PDF_FALSO}
  ]);
  await page.getByRole('button',{name:'Salvar Alterações',exact:true}).click();
  await expect(page.getByText('Anexo recusado',{exact:true})).toBeVisible();
  await expect(page.locator('input[name=arquivos]')).toHaveValue('');
  await expect(page.getByText('Anexos pendentes: segundo.pdf')).toBeVisible();
  await page.getByRole('button',{name:'Salvar Alterações',exact:true}).click();
  await expect(page).toHaveURL(/casos\/21\/eventos\/7$/);
  expect(enviados).toEqual(['primeiro.pdf','segundo.pdf','segundo.pdf']);
});

test('antivirus: limite de 100 MB validado antes de enviar', async ({ page }) => {
  await setupArquivos(page, { arquivos: [] });
  await page.addInitScript(() => {
    const original = Object.getOwnPropertyDescriptor(Blob.prototype, 'size').get;
    Object.defineProperty(File.prototype, 'size', { get() {
      if (this.name === 'grande.txt') return 105 * 1024 * 1024;
      if (this.name === 'limite.txt') return 100 * 1024 * 1024;
      return original.call(this);
    }});
  });
  let uploads = 0;
  await page.route('**/api/caso/21/arquivos', route => {
    if (route.request().method() !== 'POST') return route.fallback();
    uploads++;
    return route.fulfill({ status: 503, json: { success: false, error: {
      code: 'VERIFICACAO_INDISPONIVEL', message: 'Scanner de teste indisponível'
    }}});
  });
  await page.goto('/casos/21?aba=arquivos');
  await page.getByTestId('input-envio').setInputFiles({name:'grande.txt',mimeType:'text/plain',buffer:Buffer.from('teste')});
  await expect(page.getByText('Arquivo acima de 100 MB', {exact:false}).first()).toBeVisible();
  expect(uploads).toBe(0);
  await page.getByTestId('input-envio').setInputFiles({name:'limite.txt',mimeType:'text/plain',buffer:Buffer.from('teste')});
  await expect.poll(() => uploads).toBe(1);
});

test('antivirus: evento recusa acima de 100 MB antes de transmitir', async ({ page }) => {
  await setup(page);
  await page.goto('/');
  const result = await page.evaluate(async () => {
    const { enviarAnexosEvento } = await import('/src/lib/utils/anexos-evento.ts');
    const file = new File(['teste'], 'grande.txt');
    Object.defineProperty(file, 'size', { value: 105 * 1024 * 1024 });
    const data = new FormData(); data.append('arquivos', file);
    try { await enviarAnexosEvento(21, data, new Set(), () => {}); }
    catch (error) { return error.message; }
  });
  expect(result).toBe('Arquivo acima de 100 MB');
});

for (const tela of [
  { rota: '/casos/21?aba=arquivos', base: 'evento/8', papel: 'admin' },
  { rota: '/casos/21?aba=arquivos', base: 'evento/8', papel: 'colab_proj' },
  { rota: '/plantao/orientacoes-juridicas/41?aba=arquivos', base: 'orientacao_juridica/41' },
  { rota: '/processos/51?aba=arquivos', base: 'processos/51' },
  { rota: '/plantao/atendidos-assistidos/11?aba=arquivos', base: 'atendido/11' },
]) {
  test(`pastas aninhadas: ${tela.base} ${tela.papel || 'admin'} navega, recarrega e baixa`, async ({ page }) => {
    const evento = tela.base.startsWith('evento/');
    const contexto = evento
      ? await setupArquivos(page, { urole: tela.papel, anexos: [{ id: 50, id_evento: 8, nome: 'Prova.pdf' }] })
      : tela.base.startsWith('processos/') ? await setupProcesso(page) : await setup(page);
    const pastas = [
      { id: 71, nome: 'Provas', id_pasta_pai: null },
      { id: 72, nome: 'Audiência', id_pasta_pai: 71 },
    ];
    const arquivos = [arquivoFicticio(50, 'Prova.pdf', { id_pasta: 72 })];
    const escritas = [];
    const downloads = [];
    await page.route(`**/api/${tela.base}/**`, async (route) => {
      const req = route.request();
      if (req.method() !== 'GET') escritas.push(req.method() + ' ' + req.url());
      if (req.url().endsWith('/download')) {
        downloads.push(new URL(req.url()).pathname);
        return route.fulfill({ body: PDF_FALSO, contentType: 'application/pdf' });
      }
      if (req.url().endsWith('/pastas')) return route.fulfill({ json: { success: true, data: { pastas } } });
      if (req.url().endsWith('/arquivos')) return route.fulfill({ json: { success: true, data: { arquivos } } });
      return route.fallback();
    });
    if (tela.base.startsWith('atendido/')) await page.route('**/api/atendido/11/arvore?*', (route) => route.fulfill({ json: { success: true, data: {
      no: '', itens: [{ chave: 'atendido:11', tipo: 'dono', dono: { tipo: 'atendido', id: 11 }, rotulo: 'Documentos pessoais', arquivos: 1, filhos: true, pode_enviar: true }], total: 1, page: 1, per_page: 50,
    } } }));
    await page.goto(tela.rota);
    if (evento) {
      await page.getByRole('button', { name: /Eventos.*1 arquivo/ }).click();
      await page.getByRole('button', { name: /Evento 8.*1 arquivo/ }).click();
    }
    if (tela.base.startsWith('atendido/')) await page.getByRole('button', { name: /Documentos pessoais.*1 arquivo/ }).click();
    const navegador = page.getByTestId('navegador-arquivos');
    const breadcrumb = page.getByRole('navigation', { name: 'Caminho dos arquivos' });
    await expect(page.getByRole('group', { name: 'Pasta Provas', exact: true })).toContainText('1 arquivo');
    await expect(linhaArquivo(page, 'Prova.pdf')).toHaveCount(0);
    if (evento) {
      await expect(navegador.getByRole('button', { name: 'Nova pasta', exact: true })).toHaveCount(0);
      await expect(navegador.getByRole('button', { name: 'Ações da pasta Provas', exact: true })).toHaveCount(0);
    }
    await page.getByRole('group', { name: 'Pasta Provas', exact: true }).getByRole('button').first().click();
    await page.getByRole('group', { name: 'Pasta Audiência', exact: true }).getByRole('button').first().click();
    await expect(linhaArquivo(page, 'Prova.pdf')).toBeVisible();
    await expect(breadcrumb).toContainText('Provas');
    await expect(breadcrumb).toContainText('Audiência');
    await page.reload();
    await expect(linhaArquivo(page, 'Prova.pdf')).toBeVisible();
    await page.getByRole('button', { name: 'Ações de Prova.pdf', exact: true }).click();
    const download = page.waitForEvent('download');
    await page.getByRole('menuitem', { name: 'Baixar', exact: true }).click();
    expect((await download).suggestedFilename()).toBe('Prova.pdf');
    await breadcrumb.getByRole('button', { name: 'Provas', exact: true }).click();
    await expect(page.getByRole('group', { name: 'Pasta Audiência', exact: true })).toBeVisible();
    await expect(linhaArquivo(page, 'Prova.pdf')).toHaveCount(0);
    if (evento) {
      await breadcrumb.getByRole('button', { name: 'Evento 8', exact: true }).click();
      await expect(page.getByRole('group', { name: 'Pasta Provas', exact: true })).toBeVisible();
      await breadcrumb.getByRole('button', { name: 'Arquivos', exact: true }).click();
      await expect(page.getByRole('group', { name: 'Pasta Provas', exact: true })).toHaveCount(0);
    }
    expect(downloads).toEqual([`/api/${tela.base}/arquivos/50/download`]);
    expect(escritas).toEqual([]);
    expect(contexto.errors).toEqual([]);
  });
}

// --- Voltar contextual e detalhe da orientação ----------------------------
test("helper voltar: tela anterior, padrão e salvamento sem o formulário no histórico", async () => {
  const { build } = require("../../web/node_modules/esbuild");
  const path = require("node:path");
  const bundle = await build({
    entryPoints: [path.resolve(__dirname, "../../web/src/lib/navegacao.ts")],
    bundle: true, write: false, format: "cjs", platform: "neutral",
    plugins: [{ name: "app-navigation", setup(b) {
      b.onResolve({ filter: /^\$app\/navigation$/ }, (a) => ({ path: a.path, namespace: "teste" }));
      b.onLoad({ filter: /.*/, namespace: "teste" }, () => ({ contents:
        "export const goto = async (url, o) => { globalThis.chamadas.push(['goto', url, o ?? {}]); };" +
        "export const refreshAll = async () => { globalThis.chamadas.push(['refreshAll']); };" }));
    } }],
  });
  const mod = { exports: {} };
  new Function("module", "exports", bundle.outputFiles[0].text)(mod, mod.exports);
  const { telaAnterior, voltar, aposSalvar, aoNavegar } = mod.exports;
  const base = "http://app.test";
  const hist = (urls, index = urls.length - 1) => ({
    currentEntry: { index, url: base + urls[index] },
    entries: () => urls.map((u) => ({ url: base + u })),
  });
  globalThis.chamadas = [];
  globalThis.history = { back: () => globalThis.chamadas.push(["back"]) };

  // Sem Navigation API, link direto ou anterior do outro lado (login): sem tela anterior.
  expect(telaAnterior(undefined)).toBeNull();
  expect(telaAnterior(hist(["/casos/1"]))).toBeNull();
  expect(telaAnterior(hist(["/login", "/casos/1"]))).toBeNull();
  expect(telaAnterior(hist(["/casos?page=2", "/casos/1"]))).toBe(base + "/casos?page=2");
  expect(telaAnterior(hist(["/plataforma", "/plataforma/novo"]))).toBe(base + "/plataforma");

  globalThis.navigation = hist(["/casos/1"]);
  await voltar("/casos");
  globalThis.navigation = hist(["/plantao/orientacoes-juridicas/41", "/plantao/atendidos-assistidos/11"]);
  await voltar("/plantao/atendidos-assistidos");
  expect(chamadas.splice(0)).toEqual([["goto", "/casos", {}], ["back"]]);

  // Editar aberto do detalhe: salvar volta ao detalhe (com a query que tinha) e recarrega.
  globalThis.navigation = hist(["/orient", "/orient/41?aba=x", "/orient/41/editar"]);
  await aposSalvar("/orient/41");
  await aoNavegar({ type: "popstate" });
  await aoNavegar({ type: "popstate" });
  expect(chamadas.splice(0)).toEqual([["back"], ["refreshAll"]]);
  // Criação (anterior é a lista) ou link direto: troca o formulário pelo destino.
  globalThis.navigation = hist(["/orient", "/orient/nova"]);
  await aposSalvar("/orient/77");
  globalThis.navigation = undefined;
  await aposSalvar("/orient/77");
  const trocar = ["goto", "/orient/77", { replace: true, refreshAll: true }];
  expect(chamadas.splice(0)).toEqual([trocar, trocar]);
  delete globalThis.navigation;
  delete globalThis.history;
});

async function setupOrientacaoNavegacao(page) {
  const orientacaoCompleta = { ...orientacao, status: true, data_criacao: "2026-03-02T14:30:00",
    usuario: { id: 1, nome: "Admin Teste" }, atendidos: [{ id: 11, nome: "Pessoa Teste" }] };
  const estado = await setup(page, { orientacao: orientacaoCompleta });
  const lista = { items: [orientacaoCompleta], total: 1, total_pages: 1, page: 1, per_page: 20 };
  await page.route(/\/api\/orientacao_juridica\?/, (r) => r.fulfill({ json: { success: true, data: lista } }));
  await page.route(/\/api\/atendido\?/, (r) => r.fulfill({ json: { success: true, data: { ...lista, items: [atendido] } } }));
  return estado;
}

test("orientação: cabeçalho no padrão do caso; Editar → Cancelar/Salvar volta ao detalhe", async ({ page }) => {
  const { errors, writes } = await setupOrientacaoNavegacao(page);
  await page.goto("/plantao/orientacoes-juridicas");
  await page.getByRole("link", { name: "Visualizar" }).first().click();
  await expect(page).toHaveURL(/\/orientacoes-juridicas\/41$/);

  // Número com o selo ao lado; atendido logo abaixo; depois área · subárea.
  const titulo = page.getByRole("heading", { name: "Orientação #41" });
  const atendidos = page.getByTestId("atendidos-detalhe");
  const area = page.getByText("Cível · Família");
  await expect(page.getByTestId("selo-status")).toHaveText("Ativo");
  await expect(atendidos).toHaveText("Pessoa Teste");
  const y = async (l) => (await l.boundingBox()).y;
  expect(await y(titulo)).toBeLessThan(await y(atendidos));
  expect(await y(atendidos)).toBeLessThan(await y(area));
  // Descrição primeiro, em 2 de 3 colunas; Informações gerais à direita, só data e autor.
  const descricao = page.locator('[data-slot="card"]', { hasText: "Orientação original" });
  const info = page.locator('[data-slot="card"]', { hasText: "Informações gerais" });
  const [bd, bi] = [await descricao.boundingBox(), await info.boundingBox()];
  expect(bd.x).toBeLessThan(bi.x);
  expect(bd.width).toBeGreaterThan(bi.width * 1.8);
  expect(Math.abs(bd.y - bi.y)).toBeLessThan(2);
  await expect(info.locator("dt")).toHaveText(["Data de criação", "Criado por"]);
  await expect(info).toContainText("Admin Teste");

  // Editar → Cancelar volta ao detalhe.
  await page.getByRole("link", { name: "Editar" }).click();
  await expect(page).toHaveURL(/\/41\/editar$/);
  await page.getByRole("link", { name: "Cancelar" }).click();
  await expect(page).toHaveURL(/\/orientacoes-juridicas\/41$/);

  // Editar → Salvar volta ao detalhe atualizado, e o Voltar seguinte vai à lista
  // (o formulário não fica no histórico).
  await page.getByRole("link", { name: "Editar" }).click();
  await page.locator("[name=descricao]").fill("Descrição revisada");
  await page.getByRole("button", { name: "Salvar Alterações" }).click();
  await expect(page).toHaveURL(/\/orientacoes-juridicas\/41$/);
  await expect(page.getByText("Descrição revisada")).toBeVisible();
  expect(writes.at(-1).body.descricao).toBe("<p>Descrição revisada</p>");
  await page.getByRole("link", { name: "Voltar" }).click();
  await expect(page).toHaveURL(/\/orientacoes-juridicas$/);
  expect(errors).toEqual([]);
});

test("orientação: detalhes do atendido → Voltar volta à orientação; link direto cai na lista", async ({ page }) => {
  const { errors } = await setupOrientacaoNavegacao(page);
  await page.goto("/plantao/orientacoes-juridicas/41");
  // Aberto direto: Voltar não tem tela anterior do app e vai à listagem.
  await page.getByRole("link", { name: "Voltar" }).click();
  await expect(page).toHaveURL(/\/orientacoes-juridicas$/);
  await page.getByRole("link", { name: "Visualizar" }).first().click();
  await page.getByRole("link", { name: "Ver Detalhes" }).first().click();
  await expect(page).toHaveURL(/\/atendidos-assistidos\/11$/);
  await page.getByRole("link", { name: "Voltar" }).click();
  await expect(page).toHaveURL(/\/orientacoes-juridicas\/41$/);
  await expect(page.getByRole("heading", { name: "Orientação #41" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("nova orientação: Cadastrar novo atendido preserva o preenchido e associa o criado", async ({ page }) => {
  const { errors } = await setupOrientacaoNavegacao(page);
  const criados = [];
  await page.route(/\/api\/atendido$/, async (r) => {
    if (r.request().method() !== "POST") return r.fallback();
    criados.push(r.request().postDataJSON());
    await r.fulfill({ json: { success: true, data: { ...atendido, id: 99, nome: "Pessoa Nova" } } });
  });
  await page.goto("/plantao/orientacoes-juridicas");
  await page.getByRole("link", { name: "Nova Orientação" }).first().click();
  await page.locator("[name=descricao]").fill("Dúvida sobre pensão");

  // Cancelar o cadastro volta sem perder a descrição.
  await page.getByRole("link", { name: "Cadastrar novo atendido" }).click();
  await expect(page).toHaveURL(/novo-atendido\?retorno=/);
  await page.getByRole("link", { name: "Cancelar" }).click();
  await expect(page).toHaveURL(/nova-orientacao-juridica$/);
  await expect(page.locator("[name=descricao]")).toHaveText("Dúvida sobre pensão");

  // Salvar o cadastro volta com a descrição e o atendido associado.
  // O cadastro chega preenchido pelo próprio rascunho (#326), sem digitar campo a campo.
  await page.evaluate((dados) => localStorage.setItem(
    "gl:rascunho:v1:ENS:1:/plantao/atendidos-assistidos/novo-atendido#atendido:novo",
    JSON.stringify({ dados, salvoEm: Date.now() })), {
    nome: "Pessoa Nova", data_nascimento: "1990-01-15", cpf: "529.982.247-25",
    celular: "(31) 99999-1111", email: "", estado_civil: "solteiro", logradouro: "Rua Teste",
    numero: "10", bairro: "Centro", cep: "30130-110", cidade: "Belo Horizonte", estado: "MG",
    como_conheceu: "assist", procurou_outro_local: "nao", pj_constituida: "nao" });
  await page.getByRole("link", { name: "Cadastrar novo atendido" }).click();
  await expect(page.getByTestId("aviso-rascunho")).toBeVisible();
  await page.getByRole("button", { name: "Criar Atendido" }).click();
  await expect.poll(() => criados.length, { message: "POST /atendido" }).toBe(1);
  await expect(page).toHaveURL(/nova-orientacao-juridica$/);
  await expect(page.locator("[name=descricao]")).toHaveText("Dúvida sobre pensão");
  await expect(page.getByText("Pessoa Nova", { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});

test("modal de fila: botão diz só Incluir na fila (não há cadastro ali)", async ({ page }) => {
  const { errors } = await setup(page);
  await page.goto("/plantao/atendidos-assistidos/11");
  await page.getByRole("button", { name: /fila/i }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByRole("dialog").getByRole("button", { name: "Incluir na fila", exact: true })).toBeVisible();
  await expect(page.getByText("Cadastrar e Incluir na Fila")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("390 px: orientações e fila (com atendido incluído) sem rolagem horizontal", async ({ page }) => {
  const { errors } = await setup(page);
  const item = { id: 1, id_atendido: 11, nome: "Pessoa Teste com Nome Bem Comprido", senha: "N001",
    prioridade: 0, psicologia: 1, status: 0, data_criacao: "2026-12-10T09:30:00", data_saida: null };
  await page.route(/\/api\/fila_atendimento$/, (r) => r.fulfill({ json: { success: true,
    data: { data: "2026-12-10", fila: [item], atendidos_cancelados: [{ ...item, id: 2, status: 2 }] } } }));
  await page.route(/\/api\/orientacao_juridica\?/, (r) => r.fulfill({ json: { success: true,
    data: { items: [{ ...orientacao, status: true, data_criacao: "2026-03-02T14:30:00" }], total: 1, total_pages: 1, page: 1, per_page: 20 } } }));
  await page.setViewportSize({ width: 390, height: 844 });
  // Diagnóstico: quem passa da borda direita da janela.
  const largos = () => page.evaluate(() => [...document.querySelectorAll("body *")]
    .filter((e) => e.getBoundingClientRect().right > innerWidth + 1 && !e.closest(".overflow-x-auto, [data-slot=sidebar]"))
    .slice(0, 5).map((e) => `${e.tagName}.${e.className}`.slice(0, 90)));
  const semRolagem = () => page.evaluate(() => document.documentElement.scrollWidth <= innerWidth);

  await page.goto("/plantao/orientacoes-juridicas");
  await expect(page.getByRole("link", { name: "Nova Orientação Jurídica" })).toBeVisible();
  expect(await semRolagem(), (await largos()).join("\n")).toBe(true);
  const botao = await page.getByRole("link", { name: "Nova Orientação Jurídica" }).boundingBox();
  expect(botao.x + botao.width).toBeLessThanOrEqual(390);

  await page.goto("/plantao/fila-atendimento");
  await expect(page.getByText("N001")).toBeVisible();
  await page.getByRole("button", { name: "Expandir" }).click();
  expect(await semRolagem(), (await largos()).join("\n")).toBe(true);
  expect(errors).toEqual([]);
});

// --- Painel de notificações do sino (#325) -----------------------------------
test("notificacoes.ts: listar por aba, marcar lida/não lida e abrir a origem", async () => {
  const { build } = require("../../web/node_modules/esbuild");
  const path = require("node:path");
  // Só a rede, a navegação e o toast são substituídos; o resto é o módulo real.
  const stubs = {
    "$app/navigation": "export const goto = async (url) => { globalThis.chamadas.push(['goto', url]); };",
    "#lib/api-client.ts": "export const api = globalThis.apiFalsa;",
    "svelte-sonner": "export const toast = { success: (m) => globalThis.chamadas.push(['ok', m]), error: (m) => globalThis.chamadas.push(['erro', m]) };",
  };
  const bundle = await build({
    entryPoints: [path.resolve(__dirname, "../../web/src/lib/notificacoes.ts")],
    bundle: true, write: false, format: "cjs", platform: "node",
    plugins: [{ name: "stubs", setup(b) {
      b.onResolve({ filter: /^(\$app\/navigation|#lib\/api-client\.ts|svelte-sonner)$/ },
        (a) => ({ path: a.path, namespace: "teste" }));
      b.onLoad({ filter: /.*/, namespace: "teste" }, (a) => ({ contents: stubs[a.path] }));
    } }],
  });
  globalThis.chamadas = [];
  let falhar = false;
  globalThis.apiFalsa = {
    get: async (url) => { chamadas.push(["get", url]); return url === "notificacao/nao-lidas" ? { total: 7 } : { items: [{ id: 1 }] }; },
    patch: async (url, body) => { chamadas.push(["patch", url, body]); if (falhar) throw new Error("falha"); },
  };
  const mod = { exports: {} };
  new Function("module", "exports", "require", bundle.outputFiles[0].text)(mod, mod.exports, require);
  const { listarPorLeitura, marcarLeitura, abrirNotificacao } = mod.exports;

  expect(await listarPorLeitura(false)).toEqual([{ id: 1 }]);
  await listarPorLeitura(true);
  expect(chamadas.splice(0)).toEqual([
    ["get", "notificacao/?lida=nao&per_page=20"], ["get", "notificacao/?lida=sim&per_page=20"]]);

  // Desmarcar envia lida: false, atualiza o item e relê o contador.
  const n = { id: 5, lida: true, tipo: "evento", id_caso: 21, id_referencia: 8 };
  expect(await marcarLeitura(n, false)).toBe(true);
  expect(n.lida).toBe(false);
  expect(chamadas.splice(0)).toEqual([
    ["patch", "notificacao/5/lida", { lida: false }], ["get", "notificacao/nao-lidas"]]);
  // Mesmo estado: nada a gravar.
  expect(await marcarLeitura(n, false)).toBe(false);
  expect(chamadas.splice(0)).toEqual([]);

  // Falha: avisa e não muda o item.
  falhar = true;
  expect(await marcarLeitura(n, true)).toBe(false);
  expect(n.lida).toBe(false);
  expect(chamadas.splice(0)).toEqual([
    ["patch", "notificacao/5/lida", { lida: true }], ["erro", "Erro ao marcar como lida"]]);

  // Abrir marca como lida e vai à origem; sem origem, só marca.
  falhar = false;
  await abrirNotificacao(n);
  await abrirNotificacao({ id: 6, lida: false, tipo: null });
  expect(n.lida).toBe(true);
  expect(chamadas.splice(0)).toEqual([
    ["patch", "notificacao/5/lida", { lida: true }], ["get", "notificacao/nao-lidas"],
    ["goto", "/casos/21/eventos/8"],
    ["patch", "notificacao/6/lida", { lida: true }], ["get", "notificacao/nao-lidas"]]);
});

async function notificacoesSetup(page) {
  const ctx = await setup(page);
  const notif = (id, lida, campos) => ({ id, lida, acao: `Aviso ${id}`, detalhe: `Detalhe ${id}`,
    data: "2026-12-10T09:00:00", data_criacao: "2026-12-10T09:00:00", id_executor_acao: 1,
    id_usu_notificar: 1, tipo: null, id_caso: null, id_referencia: null,
    data_arquivamento: null, executor: "Admin Teste", ...campos });
  const lista = [notif(3, false, { tipo: "caso", id_caso: 21, acao: "Você foi incluído no caso 21" }),
    notif(2, false), notif(1, true, { acao: "Aviso já lido" })];
  const patches = [];
  await page.route(/\/api\/notificacao\//, async (route) => {
    const req = route.request(), url = new URL(req.url());
    const p = url.pathname.replace(/^\/api\/notificacao\/?/, "");
    let data = null;
    if (req.method() === "PATCH") {
      patches.push([p, req.postDataJSON?.() ?? null]);
      if (p === "lidas") lista.forEach((n) => (n.lida = true));
      else lista.find((n) => `${n.id}/lida` === p).lida = req.postDataJSON()?.lida ?? true;
    } else if (p === "nao-lidas") data = { total: lista.filter((n) => !n.lida).length };
    else {
      const lida = url.searchParams.get("lida");
      const items = lista.filter((n) => lida === null || n.lida === (lida === "sim"));
      data = { items, total: items.length, page: 1, per_page: 20, total_pages: 1 };
    }
    await route.fulfill({ json: { success: true, data } });
  });
  return { ...ctx, lista, patches };
}

test("sino: painel com abas, marcar lida, Esc, Ver todas e ir à origem", async ({ page }) => {
  const { errors, patches } = await notificacoesSetup(page);
  await page.goto("/plantao/assistencias-judiciarias/31/editar");
  const sino = page.getByRole("button", { name: "Notificações" });
  await expect(sino).toContainText("2");
  await sino.click();

  // Abre por cima da tela, sem navegar, na aba Não lidas.
  const painel = page.getByRole("dialog", { name: "Notificações" });
  await expect(painel).toBeVisible();
  await expect(page).toHaveURL(/\/assistencias-judiciarias\/31\/editar$/);
  await expect(painel.getByRole("tab", { name: "Não lidas" })).toHaveAttribute("aria-selected", "true");
  const itens = painel.getByRole("tabpanel").getByTestId("notificacao");
  await expect(itens).toHaveCount(2);
  await expect(itens.first()).toContainText("Detalhe 3");

  await painel.getByRole("tab", { name: "Lidas", exact: true }).click();
  await expect(itens).toHaveCount(1);
  await expect(itens.first()).toContainText("Aviso já lido");
  await painel.getByRole("tab", { name: "Não lidas" }).click();

  // Envelope: marca como lida, a notificação passa para a outra aba e o sino atualiza.
  const aviso2 = itens.filter({ hasText: "Aviso 2" });
  await aviso2.hover();
  await aviso2.getByRole("button", { name: "Marcar como lida" }).click();
  await expect(itens).toHaveCount(1);
  await expect(sino).toContainText("1");
  await painel.getByRole("tab", { name: "Lidas", exact: true }).click();
  await expect(itens).toHaveCount(2);
  // E desmarca de volta.
  await itens.filter({ hasText: "Aviso 2" }).getByRole("button", { name: "Marcar como não lida" }).click();
  await expect(itens).toHaveCount(1);
  await expect(sino).toContainText("2");

  // Esc fecha e devolve o foco ao sino.
  await page.keyboard.press("Escape");
  await expect(painel).toBeHidden();
  await expect(sino).toBeFocused();

  // Reabre sempre em Não lidas; "Ver todas" leva à página completa.
  await sino.click();
  await expect(painel.getByRole("tab", { name: "Não lidas" })).toHaveAttribute("aria-selected", "true");
  await painel.getByRole("link", { name: "Ver todas" }).click();
  await expect(page).toHaveURL(/\/notificacoes$/);
  await expect(painel).toBeHidden();

  // Clicar na notificação marca como lida, fecha e vai ao caso.
  await sino.click();
  await painel.getByRole("button", { name: /Você foi incluído no caso 21/ }).click();
  await expect(page).toHaveURL(/\/casos\/21$/);
  await expect(painel).toBeHidden();
  await expect(sino).toContainText("1");
  expect(patches).toEqual([["2/lida", { lida: true }], ["2/lida", { lida: false }], ["3/lida", { lida: true }]]);
  expect(errors).toEqual([]);
});

test("sino: marcar todas como lidas no painel e painel em tela cheia no celular", async ({ page }) => {
  const { errors, patches } = await notificacoesSetup(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/plantao/assistencias-judiciarias/31/editar");
  const sino = page.getByRole("button", { name: "Notificações" });
  await sino.click();
  const painel = page.getByRole("dialog", { name: "Notificações" });
  await expect(painel.getByRole("tabpanel").getByTestId("notificacao")).toHaveCount(2);
  expect((await painel.boundingBox()).width).toBe(390);

  await painel.getByRole("button", { name: "Marcar todas como lidas" }).click();
  await expect(painel.getByText("Nenhuma notificação não lida.")).toBeVisible();
  await expect(painel.getByRole("button", { name: "Marcar todas como lidas" })).toHaveCount(0);
  await expect(sino).not.toContainText(/\d/);
  expect(patches).toEqual([["lidas", null]]);
  expect(errors).toEqual([]);
});

// --- Cadastro de novo atendido (#365) e Relator do Caso (#323) ---------------
const RASCUNHO_NOVO_ATENDIDO = "gl:rascunho:v1:ENS:1:/plantao/atendidos-assistidos/novo-atendido#atendido:novo";
async function abrirNovoAtendido(page, dados) {
  const pedidos = [];
  await page.route(/\/api\/atendido\/?$/, async (r) => {
    if (r.request().method() !== "POST") return r.fallback();
    pedidos.push(r.request().postDataJSON());
    await r.fulfill({ status: 201, json: { success: true, data: { ...atendido, id: 11 } } });
  });
  await page.addInitScript(([chave, d]) => {
    if (!sessionStorage.getItem("rascunho-semeado")) {
      localStorage.setItem(chave, JSON.stringify({ dados: d, salvoEm: Date.now() }));
      sessionStorage.setItem("rascunho-semeado", "1");
    }
  }, [RASCUNHO_NOVO_ATENDIDO, {
    nome: "Pessoa Nova", data_nascimento: "1990-01-15", cpf: "", cnpj: "", celular: "(31) 99999-1111",
    email: "", estado_civil: "solteiro", logradouro: "Rua Teste", numero: "", bairro: "",
    cep: "30130-110", cidade: "Belo Horizonte", estado: "MG", como_conheceu: "orgaos_pub",
    procurou_outro_local: "nao", pj_constituida: "nao", ...dados }]);
  await page.goto("/plantao/atendidos-assistidos/novo-atendido");
  await expect(page.getByTestId("aviso-rascunho")).toBeVisible();
  return pedidos;
}
const criarAtendido = (page) => page.getByRole("button", { name: "Criar Atendido", exact: true }).click();

test("novo atendido (#365): CPF, CNPJ, número, bairro e indicação do órgão são opcionais; CNPJ informado é conferido", async ({ page }) => {
  const { errors } = await setup(page);
  // Sem bairro na resposta do CEP, para conferir que o campo vazio passa.
  await page.route("https://viacep.com.br/**", (r) =>
    r.fulfill({ json: { ...endereco, bairro: "", localidade: endereco.cidade, uf: "MG" } }));
  const pedidos = await abrirNovoAtendido(page, {});
  await expect(page.getByLabel("Indicação do Órgão (opcional)")).toHaveValue("");
  await page.locator("[name=cnpj]").fill("12.345.678/0001-90");
  await criarAtendido(page);
  await expect(page.getByText("CNPJ inválido", { exact: true })).toBeVisible();
  expect(pedidos).toHaveLength(0);
  await page.locator("[name=cnpj]").fill("");
  await criarAtendido(page);
  await expect.poll(() => pedidos.length).toBe(1);
  expect(pedidos[0]).toMatchObject({ cpf: "", numero: "", bairro: "", como_conheceu: "orgaos_pub" });
  expect(pedidos[0].indicacao_orgao ?? "").toBe("");
  expect(errors).toEqual([]);
});

test("novo atendido (#365): 'Pretende constituir PJ?' só com PJ = Não, com Sim, Não e Talvez", async ({ page }) => {
  const { errors } = await setup(page);
  const pedidos = await abrirNovoAtendido(page, { cpf: "529.982.247-25", numero: "10", bairro: "Centro" });
  const pretende = page.getByRole("combobox", { name: "Pretende constituir PJ?", exact: true });
  await pretende.click();
  await expect(page.getByRole("option")).toHaveText(["Sim", "Não", "Talvez"]);
  await page.getByRole("option", { name: "Talvez", exact: true }).click();
  await expect(page.getByRole("option")).toHaveCount(0);
  await page.getByRole("combobox", { name: "PJ Constituída?", exact: true }).click();
  await page.getByRole("option", { name: "Sim", exact: true }).click();
  await expect(pretende).toHaveCount(0);
  await expect(page.getByRole("option")).toHaveCount(0);
  await page.getByRole("combobox", { name: "PJ Constituída?", exact: true }).click();
  await page.getByRole("option", { name: "Não", exact: true }).click();
  await expect(pretende).toBeVisible();
  await criarAtendido(page);
  await expect.poll(() => pedidos.length).toBe(1);
  expect(pedidos[0].pretende_constituir_pj).toBe("talvez");
  expect(errors).toEqual([]);
});

test("novo atendido (#365): PJ constituída pergunta se o atendido é o representante; se não, só o nome é obrigatório", async ({ page }) => {
  const { errors } = await setup(page);
  const pedidos = await abrirNovoAtendido(page, { cpf: "529.982.247-25", numero: "10", bairro: "Centro", pj_constituida: "sim" });
  const pergunta = page.getByRole("combobox", { name: "O atendido é o representante?", exact: true });
  await expect(pergunta).toBeVisible();
  await criarAtendido(page);
  await expect(page.getByText("Informe se o atendido é o representante", { exact: true })).toBeVisible();
  expect(pedidos).toHaveLength(0);

  await pergunta.click();
  await page.getByRole("option", { name: "Não", exact: true }).click();
  await expect(page.getByLabel("CPF do Representante (opcional)")).toBeVisible();
  await criarAtendido(page);
  await expect(page.getByText("Nome do representante é obrigatório", { exact: true })).toBeVisible();
  expect(pedidos).toHaveLength(0);

  await page.locator("[name=nome_repres_legal]").fill("Maria Representante");
  await criarAtendido(page);
  await expect.poll(() => pedidos.length).toBe(1);
  expect(pedidos[0]).toMatchObject({ pj_constituida: "sim", repres_legal: false, nome_repres_legal: "Maria Representante" });

  // Sim esconde os dados do representante.
  await page.goto("/plantao/atendidos-assistidos/novo-atendido");
  await page.getByRole("combobox", { name: "PJ Constituída?", exact: true }).click();
  await page.getByRole("option", { name: "Sim", exact: true }).click();
  await pergunta.click();
  await page.getByRole("option", { name: "Sim", exact: true }).click();
  await expect(page.locator("[name=nome_repres_legal]")).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("caso (#323): o papel do usuário responsável aparece como Relator do Caso", async ({ page }) => {
  const { errors } = await setup(page);
  await page.goto("/casos/21");
  await expect(page.getByText("Relator do Caso", { exact: true })).toBeVisible();
  await expect(page.getByText(/usuário responsável/i)).toHaveCount(0);
  await page.goto("/casos/21/editar");
  await expect(page.getByText("Relator do Caso", { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/usuário responsável/i)).toHaveCount(0);
  expect(errors).toEqual([]);
});

test("Meus Casos (#323): filtra por participante e mantém Cadastrados por mim à parte", async ({ page }) => {
  const { errors } = await setup(page);
  const consultas = [];
  page.on("request", (r) => {
    const u = new URL(r.url());
    if (u.pathname.replace(/\/$/, "") === "/api/caso") consultas.push(u.searchParams);
  });
  await page.goto("/casos?participante=me");
  await expect(page.getByRole("heading", { name: "Meus Casos" })).toBeVisible();
  await expect.poll(() => consultas.some((q) => q.get("participante") === "me")).toBe(true);
  expect(consultas.every((q) => !q.get("user") && !q.get("criado_por"))).toBe(true);
  await page.getByText("Cadastrados por mim", { exact: true }).click();
  await expect.poll(() => consultas.some((q) => q.get("criado_por") === "me")).toBe(true);
  expect(errors).toEqual([]);
});

// --- Auditoria do PR #512 ---------------------------------------------------------
test("parte sem triagem completa a triagem sem CPF e grava", async ({ page }) => {
  const { writes, errors } = await setup(page, { atendido: { ...atendido, cpf: null, sem_triagem: true } });
  await page.goto("/plantao/atendidos-assistidos/11/editar");
  await expect(page.locator("[name=cpf]")).toHaveValue("");
  await page.getByRole("button", { name: "Salvar Alterações", exact: true }).first().click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body.cpf ?? "").toBe("");
  expect(errors).toEqual([]);
});

test("novo atendido: rascunho com CNPJ fora do formato ou 'pretende constituir' antigo aponta o campo", async ({ page }) => {
  const { errors } = await setup(page);
  const pedidos = await abrirNovoAtendido(page, {
    cpf: "529.982.247-25", numero: "10", bairro: "Centro", como_conheceu: "assist",
    cnpj: "abc12.345.678/0001-95", pretende_constituir_pj: "depois",
  });
  await criarAtendido(page);
  await expect(page.getByText("CNPJ inválido", { exact: true })).toBeVisible();
  await expect(page.getByText("Escolha Sim, Não ou Talvez", { exact: true })).toBeVisible();
  expect(pedidos).toHaveLength(0);
  expect(errors).toEqual([]);
});

test("novo atendido: 'Qual local procurou?' só com espaços é recusado como na API", async ({ page }) => {
  const { errors } = await setup(page);
  const pedidos = await abrirNovoAtendido(page, {
    cpf: "529.982.247-25", numero: "10", bairro: "Centro", como_conheceu: "assist",
    procurou_outro_local: "sim", procurou_qual_local: "   ",
  });
  await criarAtendido(page);
  await expect(page.getByText("Informe qual local procurou", { exact: true })).toBeVisible();
  expect(pedidos).toHaveLength(0);
  await page.locator("[name=procurou_qual_local]").fill("  Defensoria  ");
  await criarAtendido(page);
  await expect.poll(() => pedidos.length).toBe(1);
  expect(pedidos[0].procurou_qual_local).toBe("Defensoria");
  expect(errors).toEqual([]);
});

test("novo atendido: PJ constituída e Procurou outro local começam sem resposta e são exigidas", async ({ page }) => {
  const { errors } = await setup(page);
  await page.goto("/plantao/atendidos-assistidos/novo-atendido");
  for (const nome of ["PJ Constituída?", "Procurou outro local?"])
    await expect(page.getByRole("combobox", { name: nome, exact: true })).toHaveText(nome);
  await expect(page.getByRole("combobox", { name: "Pretende constituir PJ?", exact: true })).toHaveCount(0);
  await criarAtendido(page);
  await expect(page.getByText("Selecione se a PJ está constituída", { exact: true })).toBeVisible();
  await expect(page.getByText("Selecione se procurou outro local", { exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});

test("edição: 'Pretende constituir PJ' antigo é apontado junto ao campo e preservado", async ({ page }) => {
  const { writes, errors } = await setup(page, { atendido: { ...atendido, pretende_constituir_pj: "Aguardando retorno" } });
  await page.goto("/plantao/atendidos-assistidos/11/editar");
  await expect(page.getByText("Resposta do cadastro antigo: “Aguardando retorno”. Escolha Sim, Não ou Talvez.")).toBeVisible();
  await page.locator("[name=nome]").fill("Pessoa revisada");
  await page.getByRole("button", { name: "Salvar Alterações", exact: true }).first().click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body.pretende_constituir_pj).toBe("Aguardando retorno");
  expect(errors).toEqual([]);
});

test("edição: CPF já informado pode ser apagado (decisão de 14/12)", async ({ page }) => {
  const { writes, errors } = await setup(page);
  await page.goto("/plantao/atendidos-assistidos/11/editar");
  await expect(page.locator("[name=cpf]")).toHaveValue(atendido.cpf);
  await page.locator("[name=cpf]").click();
  await page.locator("[name=cpf]").fill("");
  await page.getByRole("button", { name: "Salvar Alterações", exact: true }).first().click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body.cpf).toBe("");
  expect(errors).toEqual([]);
});

test('DJEN: Importar e Descartar explicam a ação no tooltip, também pelo teclado', async ({ page }) => {
  const state = await acervoSetup(page);
  await page.goto('/djen');
  await page.getByRole('checkbox', { name: 'Selecionar publicação 98001' }).check();
  const importar = page.getByRole('button', { name: 'Importar', exact: true });
  const descartar = page.getByRole('button', { name: 'Descartar', exact: true });
  await expect(importar).toHaveAccessibleDescription(/mesmo número CNJ da unidade ativa.*processo sem caso.*evento e notificação.*pertinente.*monitorado pelo número/);
  await expect(descartar).toHaveAccessibleDescription(/descartada.*não pertinente.*continua no acervo.*pode ser importada depois/);
  await importar.focus();
  await expect(page.getByRole('tooltip', { name: /^Vincula cada publicação ao processo de mesmo número CNJ/ })).toBeVisible();
  await descartar.hover();
  await expect(page.getByRole('tooltip', { name: /^Marca a publicação como descartada/ })).toBeVisible();
  // A importação sem parte também está no texto.
  await expect(importar).toHaveAccessibleDescription(/com a parte escolhida ou sem parte/);
  // Ícone de importação da tabela: mesmo texto, sem o title nativo, também pelo teclado.
  const icone = page.getByRole('button', { name: 'Importar publicação', exact: true }).first();
  await expect(icone).toHaveAccessibleDescription(/mesmo número CNJ da unidade ativa/);
  await expect(icone).not.toHaveAttribute('title');
  await icone.focus();
  // O tooltip do botão anterior ainda pode estar saindo: confere o do ícone (o último aberto).
  await expect(page.getByRole('tooltip', { name: /^Vincula cada publicação/ }).last()).toBeVisible();
  // Confirmação do lote.
  await importar.click();
  const confirmar = page.getByRole('dialog').getByRole('button', { name: /^Confirmar importação/ });
  await expect(confirmar).toHaveAccessibleDescription(/mesmo número CNJ da unidade ativa/);
  await page.getByRole('dialog').getByRole('button', { name: 'Fechar', exact: true }).click();
  // Importar de uma publicação só (Revisar) usa o mesmo texto.
  await page.getByRole('button', { name: 'Revisar', exact: true }).first().click();
  await expect(page.getByRole('button', { name: /^(Escolha a parte|Escolha o lado da parte|Importar sem parte|Confirmar parte e importar)$/ }).first())
    .toHaveAccessibleDescription(/mesmo número CNJ da unidade ativa/);
  expect(state.errors).toEqual([]);
});

test('DJEN: Descartar no detalhe da publicação explica a ação no botão e na confirmação', async ({ page }) => {
  const state = await acervoSetup(page);
  await page.route('**/api/djen/publicacoes/5', r => r.fulfill({ json: { success: true, data: {
    ...state.items[0], id: 5, ativo: true, situacao: 'pendente', tipo_comunicacao: 'Intimação',
    destinatarios: [], advogados: [], texto_html_seguro: '<p>Texto.</p>', pode_vincular: true
  } } }));
  await page.goto('/djen/publicacoes/5');
  const descartar = page.getByRole('button', { name: 'Descartar', exact: true });
  await expect(descartar).toHaveAccessibleDescription(/descartada.*continua no acervo.*pode ser importada depois/);
  await descartar.focus();
  await expect(page.getByRole('tooltip', { name: /^Marca a publicação como descartada/ })).toBeVisible();
  await page.keyboard.press('Enter');
  const confirmar = page.getByRole('alertdialog').getByRole('button', { name: 'Descartar', exact: true });
  await expect(confirmar).toHaveAccessibleDescription(/descartada.*continua no acervo/);
  expect(state.errors).toEqual([]);
});

// --- Documentos gerados (docxtpl) ---------------------------------------------
const tipoProcuracao = { tipo: 'procuracao', titulo: 'Procuração', descricao: 'Procuração do assistido.', donos: ['caso', 'processo'] };
function campoDoc(nome, rotulo, valor, extra = {}) {
  return { nome, rotulo, tipo: 'texto', obrigatorio: true, grupo: 'cadastro', origem: 'do cadastro do atendido',
    valor, maximo: 120, sugestoes: [], ajuda: '', ...extra };
}
function formularioProcuracao(extra = {}) {
  return {
    tipo: 'procuracao', titulo: 'Procuração', dono: { tipo: 'caso', id: 21 },
    atendidos: [{ id: 11, nome: 'Pessoa Teste' }], atendido_id: 11,
    processos: [], processo_id: null,
    campos: [
      campoDoc('nome_assistido', 'Nome do(a) assistido(a)', 'Pessoa & <Teste>'),
      campoDoc('num_cpf', 'CPF', '529.982.247-25', { tipo: 'cpf' }),
      campoDoc('sigla_estado_identidade', 'UF de emissão do documento', 'MG', { tipo: 'uf', grupo: 'preencher', origem: '' }),
      campoDoc('tipo_acao', 'Tipo da ação', '', { grupo: 'preencher', origem: '', ajuda: 'Por exemplo: ação de alimentos.' }),
      campoDoc('cidade_assinatura', 'Local da assinatura', '', { tipo: 'cidade', grupo: 'preencher', origem: '' }),
      campoDoc('data_assinatura', 'Data da assinatura', '2026-12-18', { tipo: 'data', grupo: 'preencher', origem: '' }),
    ],
    ...extra,
  };
}
async function setupDocumentos(page, { tipos = [tipoProcuracao], formulario = formularioProcuracao(), urole = 'admin', erroGerar = null, usuario = {} } = {}) {
  const estado = await setup(page, { user: { ...structuredClone(user), urole, ...usuario } });
  const pedidos = [];
  await page.route('**/api/documentos', r => r.fulfill({ json: { success: true, data: { documentos: tipos } } }));
  await page.route(/\/api\/(caso|processos|atendido)\/\d+\/documentos\/campos/, r => {
    pedidos.push(new URL(r.request().url()).search);
    r.fulfill({ json: { success: true, data: formulario } });
  });
  await page.route(/\/api\/caso\/21\/documentos\/gerar$/, r => {
    pedidos.push(r.request().postDataJSON());
    if (erroGerar) return r.fulfill({ status: 400, json: { success: false, error: erroGerar } });
    r.fulfill({ status: 201, json: { success: true, data: {
      arquivo: { id: 77, id_caso: 21, nome: 'Procuração 2026-12-18 10h00.docx' },
      dono: { tipo: 'caso', id: 21 }, modelo_sha256: 'a'.repeat(64) } } });
  });
  await page.route('**/api/caso/21/arquivos/77/download', r => r.fulfill({
    body: 'PK', headers: { 'content-type': 'application/octet-stream', 'content-disposition': 'attachment' } }));
  return { ...estado, pedidos };
}

test('documentos: sem modelo instalado, aviso no menu e nenhum botão na ficha', async ({ page }) => {
  const { errors } = await setupDocumentos(page, { tipos: [] });
  await page.goto('/documentos');
  await expect(page.getByTestId('sem-modelos')).toHaveText('Nenhum modelo de documento configurado.');
  await expect(page.locator('[data-sidebar=menu-button][href="/documentos"]')).toBeVisible();
  await page.goto('/casos/21');
  await expect(page.getByRole('heading', { name: 'Caso #21' })).toBeVisible();
  await expect(page.getByTestId('gerar-documento')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('documentos: colab_proj não vê o menu nem o botão', async ({ page }) => {
  const { errors } = await setupDocumentos(page, { urole: 'colab_proj' });
  await page.goto('/casos/21');
  await expect(page.getByRole('heading', { name: 'Caso #21' })).toBeVisible();
  await expect(page.getByTestId('gerar-documento')).toHaveCount(0);
  await expect(page.locator('[data-sidebar=menu-button][href="/documentos"]')).toHaveCount(0);
  expect(errors).toEqual([]);
});

test('documentos: procuração do caso, pré-preenchida, valida, gera, baixa e lembra o local', async ({ page }) => {
  const { errors, pedidos } = await setupDocumentos(page);
  await page.goto('/casos/21');
  await page.getByTestId('gerar-documento').click();
  await page.getByRole('menuitem', { name: 'Procuração' }).click();
  await expect(page).toHaveURL(/\/documentos\/procuracao\?dono=caso:21$/);
  await expect(page.getByRole('heading', { name: 'Procuração' })).toBeVisible();
  await expect(page.getByRole('note')).toContainText('o cadastro não muda');
  await expect(page.getByLabel('Nome do(a) assistido(a)')).toHaveValue('Pessoa & <Teste>');
  await expect(page.locator('[data-campo=nome_assistido]')).toContainText('Sugerido do cadastro do atendido');
  await expect(page.getByLabel('UF de emissão do documento')).toHaveValue('MG');

  // Validação no navegador: obrigatório e CPF.
  await page.getByLabel('CPF').fill('11111111112');
  await expect(page.getByLabel('CPF')).toHaveValue('111.111.111-12');
  await page.getByRole('button', { name: 'Gerar documento' }).click();
  await expect(page.locator('[data-campo=num_cpf]')).toContainText('CPF inválido');
  await expect(page.locator('[data-campo=tipo_acao]')).toContainText('Preenchimento obrigatório');
  expect(pedidos.filter(p => typeof p === 'object')).toHaveLength(0);

  await page.getByLabel('CPF').fill('52998224725');
  await page.getByLabel('Tipo da ação').fill('ação de alimentos');
  await page.getByLabel('Local da assinatura').fill('Cidade Exemplo');
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Gerar documento' }).click();
  expect((await download).suggestedFilename()).toBe('Procuração 2026-12-18 10h00.docx');
  const corpo = pedidos.find(p => typeof p === 'object');
  expect(corpo).toEqual({ tipo: 'procuracao', valores: {
    nome_assistido: 'Pessoa & <Teste>', num_cpf: '529.982.247-25', sigla_estado_identidade: 'MG',
    tipo_acao: 'ação de alimentos', cidade_assinatura: 'Cidade Exemplo', data_assinatura: '2026-12-18' } });
  await expect(page.getByRole('status').filter({ hasText: 'Documento salvo em Arquivos' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Abrir Arquivos' })).toHaveAttribute('href', '/casos/21?aba=arquivos');

  await page.reload();
  await expect(page.getByLabel('Local da assinatura')).toHaveValue('Cidade Exemplo');
  expect(errors).toEqual([]);
});

test('documentos: erro do servidor aparece no campo apontado', async ({ page }) => {
  const formulario = formularioProcuracao();
  formulario.campos.find(c => c.nome === 'tipo_acao').valor = 'ação';
  formulario.campos.find(c => c.nome === 'cidade_assinatura').valor = 'Cidade';
  const { errors } = await setupDocumentos(page, { formulario,
    erroGerar: { message: 'UF de emissão do documento: UF inválida', details: { field: 'sigla_estado_identidade' } } });
  await page.goto('/documentos/procuracao?dono=caso:21');
  await page.getByRole('button', { name: 'Gerar documento' }).click();
  await expect(page.locator('[data-campo=sigla_estado_identidade]')).toContainText('UF inválida');
  expect(errors).toEqual([]);
});

test('documentos: caso com dois atendidos e processo pede a escolha e recarrega os campos', async ({ page }) => {
  const formulario = formularioProcuracao({
    atendidos: [{ id: 11, nome: 'Pessoa Teste' }, { id: 12, nome: 'Outra Pessoa' }], atendido_id: null,
    processos: [{ id: 5, numero: '0001234-56.2026.8.13.0024', identificacao: null }], processo_id: 5,
  });
  const { errors, pedidos } = await setupDocumentos(page, { formulario });
  await page.goto('/documentos/procuracao?dono=caso:21');
  await expect(page.getByTestId('escolher-processo')).toHaveValue('5');
  await page.getByTestId('escolher-atendido').selectOption('12');
  await expect.poll(() => pedidos.at(-1)).toBe('?tipo=procuracao&atendido=12');
  await page.getByTestId('escolher-processo').selectOption('0');
  await expect.poll(() => pedidos.at(-1)).toBe('?tipo=procuracao&atendido=12&processo=0');
  expect(errors).toEqual([]);
});

test('documentos: menu escolhe o caso pela busca e abre o formulário', async ({ page }) => {
  const { errors } = await setupDocumentos(page);
  await page.route(/\/api\/caso\/\?numero_caso=21/, r => r.fulfill({ json: { success: true, data: {
    items: [{ ...caso, clientes: [{ ...atendido }] }], total: 1, page: 1, per_page: 10, total_pages: 1 } } }));
  await page.goto('/documentos');
  await page.getByTestId('tipo-procuracao').getByRole('button', { name: 'a partir de um caso' }).click();
  await page.getByLabel('Buscar caso').fill('21');
  await page.getByRole('button', { name: 'Buscar' }).click();
  await page.getByTestId('resultados-origem').getByRole('button', { name: 'Caso #21 · Pessoa Teste' }).click();
  await expect(page).toHaveURL(/\/documentos\/procuracao\?dono=caso:21$/);
  await expect(page.getByLabel('Nome do(a) assistido(a)')).toHaveValue('Pessoa & <Teste>');
  expect(errors).toEqual([]);
});

test('documentos: ficha do atendido oferece só as declarações que saem dele e o formulário usa hora', async ({ page }) => {
  const declaracao = { tipo: 'declaracao_comparecimento', titulo: 'Declaração de comparecimento', descricao: '', donos: ['atendido'] };
  const formulario = {
    tipo: 'declaracao_comparecimento', titulo: 'Declaração de comparecimento', dono: { tipo: 'atendido', id: 11 },
    atendidos: [{ id: 11, nome: 'Pessoa Teste' }], atendido_id: 11, processos: [], processo_id: null,
    campos: [
      campoDoc('nome_assistido', 'Nome do(a) assistido(a)', 'Pessoa Teste'),
      campoDoc('hora_inicial', 'Hora de chegada', '09:05', { tipo: 'hora', origem: 'da fila de atendimento' }),
      campoDoc('cidade', 'Local da assinatura', 'Cidade', { tipo: 'cidade', grupo: 'preencher', origem: '' }),
    ],
  };
  const { errors, pedidos } = await setupDocumentos(page, { tipos: [tipoProcuracao, declaracao], formulario });
  await page.goto('/plantao/atendidos-assistidos/11');
  await page.getByTestId('gerar-documento').click();
  await expect(page.getByRole('menuitem')).toHaveText(['Declaração de comparecimento']);
  await page.getByRole('menuitem', { name: 'Declaração de comparecimento' }).click();
  await expect(page).toHaveURL(/\/documentos\/declaracao_comparecimento\?dono=atendido:11$/);
  expect(pedidos[0]).toBe('?tipo=declaracao_comparecimento');
  await expect(page.getByLabel('Hora de chegada')).toHaveAttribute('type', 'time');
  await expect(page.getByLabel('Hora de chegada')).toHaveValue('09:05');
  await expect(page.locator('[data-campo=hora_inicial]')).toContainText('Sugerido da fila de atendimento');
  await expect(page.getByRole('link', { name: 'Atendido #11' })).toHaveAttribute('href', '/plantao/atendidos-assistidos/11');
  expect(errors).toEqual([]);
});

test('documentos: lista de documentos e substabelecidos com escolha de pessoa do cadastro', async ({ page }) => {
  const formulario = formularioProcuracao({
    campos: [
      campoDoc('documentos', 'Documentos', [], { tipo: 'lista', grupo: 'preencher', origem: '', maximo: 200 }),
      campoDoc('colaboradores', 'Substabelecidos', [], { tipo: 'colaboradores', grupo: 'preencher', origem: '',
        opcoes: [{ nome: 'Professor Teste', uf_oab: 'SP', num_oab: '98.765' }] }),
      campoDoc('razoes', 'Razões', '', { grupo: 'preencher', origem: '', maximo: 2000 }),
    ],
  });
  const { errors, pedidos } = await setupDocumentos(page, { formulario });
  await page.goto('/documentos/procuracao?dono=caso:21');
  await page.getByRole('button', { name: 'Gerar documento' }).click();
  await expect(page.locator('[data-campo=documentos]')).toContainText('Preenchimento obrigatório');

  await page.getByRole('button', { name: 'Adicionar item' }).click();
  await page.getByRole('button', { name: 'Adicionar item' }).click();
  await page.getByRole('button', { name: 'Adicionar item' }).click();
  await page.getByLabel('Documentos: item 1').fill('RG & CPF');
  await page.getByLabel('Documentos: item 2').fill('vai sair');
  await page.getByLabel('Documentos: item 3').fill('Comprovante');
  await page.getByRole('button', { name: 'Remover item 2' }).click();
  await expect(page.getByLabel('Documentos: item 2')).toHaveValue('Comprovante');

  await page.getByLabel('Adicionar pessoa do cadastro').selectOption({ label: 'Professor Teste (SP 98.765)' });
  await page.getByRole('button', { name: 'Adicionar pessoa' }).click();
  await page.getByLabel('Nome 2').fill('Ana');
  await page.getByLabel('UF da OAB 2').selectOption('MG');
  await page.getByLabel('Número da OAB 2').fill('1.234');
  await expect(page.getByLabel('Razões')).toHaveJSProperty('tagName', 'TEXTAREA');
  await page.getByLabel('Razões').fill('Linha um\nLinha dois');

  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Gerar documento' }).click();
  await download;
  expect(pedidos.find(p => typeof p === 'object').valores).toEqual({
    documentos: ['RG & CPF', 'Comprovante'],
    colaboradores: [{ nome: 'Professor Teste', uf_oab: 'SP', num_oab: '98.765' }, { nome: 'Ana', uf_oab: 'MG', num_oab: '1.234' }],
    razoes: 'Linha um\nLinha dois',
  });
  expect(errors).toEqual([]);
});

test('documentos: cidade da unidade é editada na tela de unidades', async ({ page }) => {
  const { errors } = await setup(page);
  const enviados = [];
  const lista = [{ id: 1, nome: 'Belo Horizonte', sigla: 'BH', ativa: true, cidade: null, criado: '2026-01-01T00:00:00' }];
  await page.route(/\/api\/unidades\/(\?.*)?$/, r => r.fulfill({ json: { success: true, data: lista } }));
  await page.route('**/api/unidades/1', r => {
    enviados.push(r.request().postDataJSON());
    r.fulfill({ json: { success: true, data: { ...lista[0], cidade: 'Cidade Exemplo' } } });
  });
  await page.goto('/unidades');
  await page.getByTitle('Editar').click();
  await expect(page.getByText('Sugerida como local da assinatura')).toBeVisible();
  await page.getByLabel('Cidade').fill('  Cidade Exemplo ');
  await page.getByRole('button', { name: 'Salvar' }).click();
  await expect.poll(() => enviados).toEqual([{ nome: 'Belo Horizonte', sigla: 'BH', cidade: 'Cidade Exemplo', ativa: true }]);
  expect(errors).toEqual([]);
});

test('documentos: substabelecidos legíveis em 390, 768 e 1280 px', async ({ page }) => {
  const longo = 'Maria Aparecida dos Santos';
  const formulario = formularioProcuracao({
    campos: [campoDoc('colaboradores', 'Substabelecidos', [], { tipo: 'colaboradores', grupo: 'preencher', origem: '',
      opcoes: [{ nome: longo, uf_oab: 'MG', num_oab: '234.567' }] })],
  });
  const { errors } = await setupDocumentos(page, { formulario });
  for (const largura of [390, 768, 1280]) {
    await page.setViewportSize({ width: largura, height: 900 });
    await page.goto('/documentos/procuracao?dono=caso:21');
    await page.getByLabel('Adicionar pessoa do cadastro').selectOption({ index: 1 });
    const campo = await page.locator('[data-campo=colaboradores]').boundingBox();
    const nome = await page.getByLabel('Nome 1').boundingBox();
    // O nome inteiro cabe no campo: largura do texto menor que a do input.
    const cabe = await page.getByLabel('Nome 1').evaluate(el => el.scrollWidth <= el.clientWidth);
    expect(cabe, `nome truncado em ${largura}px`).toBe(true);
    expect(nome.width, `nome estreito em ${largura}px`).toBeGreaterThan(Math.min(260, campo.width * 0.5));
    for (const rotulo of ['UF da OAB 1', 'Número da OAB 1', 'Remover pessoa 1', 'Adicionar pessoa do cadastro']) {
      const caixa = await page.getByLabel(rotulo).boundingBox();
      expect(caixa.x, `${rotulo} em ${largura}px`).toBeGreaterThanOrEqual(campo.x - 1);
      expect(caixa.x + caixa.width, `${rotulo} em ${largura}px`).toBeLessThanOrEqual(campo.x + campo.width + 1);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  }
  expect(errors).toEqual([]);
});

test('documentos: local lembrado é separado por unidade e por conta', async ({ page }) => {
  const { errors } = await setupDocumentos(page, { usuario: { unidades: duasUnidades } });
  await page.addInitScript((id) => {
    // O setup fixa a unidade 1 a cada carga; a troca de unidade do teste passa pela sessão.
    const unidade = sessionStorage.getItem('unidade');
    if (unidade) localStorage.setItem('unidade_ativa', unidade);
    if (sessionStorage.getItem('preparado')) return;
    sessionStorage.setItem('preparado', '1');
    localStorage.setItem('documentos:cidade', 'Chave antiga compartilhada');
    localStorage.setItem(`documentos:cidade:ENS:1:${id + 1}`, 'Outra conta');
    localStorage.setItem(`documentos:cidade:ENS:2:${id}`, 'Cidade da NL');
  }, user.id);
  await page.goto('/documentos/procuracao?dono=caso:21');
  const local = page.getByLabel('Local da assinatura');
  await expect(local).toHaveValue('');
  await local.fill('Cidade da BH');
  const download = page.waitForEvent('download');
  await page.getByLabel('Tipo da ação').fill('ação');
  await page.getByLabel('CPF').fill('52998224725');
  await page.getByRole('button', { name: 'Gerar documento' }).click();
  await download;
  await page.evaluate(() => sessionStorage.setItem('unidade', '2'));
  await page.reload();
  await expect(local).toHaveValue('Cidade da NL');
  await page.evaluate(() => sessionStorage.setItem('unidade', '1'));
  await page.reload();
  await expect(local).toHaveValue('Cidade da BH');
  expect(errors).toEqual([]);
});

// Descrição em texto rico (editor Tiptap) no caso e na orientação jurídica.
const editorDescricao = (page) => page.getByRole("textbox", { name: "Descrição" });
async function colarHtml(page, html) {
  await editorDescricao(page).evaluate((el, conteudo) => {
    const dados = new DataTransfer();
    dados.setData("text/html", conteudo);
    dados.setData("text/plain", "colado");
    el.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dados, bubbles: true, cancelable: true }));
  }, html);
}
for (const alvo of [
  { nome: "caso", url: "/casos/21", chave: "caso" },
  { nome: "orientação", url: "/plantao/orientacoes-juridicas/41", chave: "orientacao" },
])
  test(`${alvo.nome}: descrição rica formata, cola só o permitido, salva e reabre`, async ({ page }) => {
    const { db, writes, errors } = await setup(page);
    await page.goto(`${alvo.url}/editar`);
    const editor = editorDescricao(page);
    await expect(editor).toHaveText(/original/);
    const barra = page.getByRole("toolbar", { name: "Formatação de Descrição" });
    for (const rotulo of [/Negrito/, /Itálico/, /Sublinhado/, "Subtítulo", "Lista com marcadores", "Lista numerada", "Citação", "Link"])
      await expect(barra.getByRole("button", { name: rotulo })).toBeVisible();

    // Teclado: Ctrl+A e Ctrl+B põem tudo em negrito; o botão fica pressionado.
    await editor.click();
    await page.keyboard.press("ControlOrMeta+a");
    await page.keyboard.press("ControlOrMeta+b");
    await expect(barra.getByRole("button", { name: /Negrito/ })).toHaveAttribute("aria-pressed", "true");
    await page.keyboard.press("End");
    await page.keyboard.press("Enter");
    await barra.getByRole("button", { name: "Lista numerada" }).click();
    await page.keyboard.type("primeiro item");

    // Link: javascript: é recusado; endereço sem protocolo ganha https://.
    await page.keyboard.press("Enter");
    await page.keyboard.press("Enter");
    await barra.getByRole("button", { name: "Link" }).click();
    const endereco = page.getByLabel("Endereço do link");
    await endereco.fill("javascript:alert(1)");
    await page.getByRole("button", { name: "Aplicar" }).click();
    await expect(page.getByText("Use um endereço http, https ou e-mail.")).toBeVisible();
    await endereco.fill("exemplo.org");
    await page.getByRole("button", { name: "Aplicar" }).click();
    await expect(page.getByLabel("Endereço do link")).toHaveCount(0);
    await expect(editor).toBeFocused();

    // Colar de Word/sites: fica a estrutura permitida, sem imagem, estilo ou script.
    await page.keyboard.press("Enter");
    await colarHtml(page, '<h1>Título colado</h1><p style="color:red"><span class="x">Trecho</span> <b>forte</b>'
      + '<img src="https://exemplo.org/x.png"></p><script>alert(1)</script><table><tr><td>célula</td></tr></table>');
    await expect(editor.locator("img, table, h1, script, span[style]")).toHaveCount(0);
    await expect(editor).toContainText("Trecho forte");

    await page.getByRole("button", { name: "Salvar Alterações" }).click();
    await expect.poll(() => writes.length).toBe(1);
    const html = writes[0].body.descricao;
    expect(html).toMatch(/^<p><strong>.*original<\/strong><\/p>/);
    expect(html).toContain("<ol><li><p>primeiro item</p></li></ol>");
    expect(html).toContain('href="https://exemplo.org"');
    expect(html).toContain("<strong>forte</strong>");
    expect(html).not.toMatch(/<(img|table|h1|script|span)|style=|javascript:/);

    // Exibição usa o HTML (a API devolveria o mesmo, já limpo); reabrir mantém a formatação.
    await expect(page).toHaveURL(new RegExp(`${alvo.url}$`));
    const exibicao = page.locator(".texto-rico").first();
    await expect(exibicao.locator("strong").first()).toContainText("original");
    await expect(exibicao.locator("ol li")).toHaveText("primeiro item");
    await expect(exibicao.getByRole("link", { name: "exemplo.org" })).toHaveAttribute("href", "https://exemplo.org");
    await page.goto(`${alvo.url}/editar`);
    await expect(editor.locator("ol li")).toHaveText("primeiro item");
    await expect(editor.locator("strong").first()).toContainText("original");
    expect(db[alvo.chave].descricao).toBe(html);
    expect(errors).toEqual([]);
  });

test("orientação: descrição longa não tem mais limite de 5000 caracteres na tela", async ({ page }) => {
  const { writes } = await setup(page);
  await page.goto("/plantao/orientacoes-juridicas/41/editar");
  const longo = "a".repeat(6000);
  await editorDescricao(page).fill(longo);
  await page.getByRole("button", { name: "Salvar Alterações" }).click();
  await expect.poll(() => writes.length).toBe(1);
  expect(writes[0].body.descricao).toBe(`<p>${longo}</p>`);
});

test("orientação: erro da API ao salvar o formulário mostra uma notificação só", async ({ page }) => {
  const { writes } = await setup(page, { failSave: true });
  await page.goto("/plantao/orientacoes-juridicas/41/editar");
  await editorDescricao(page).fill("Descrição grande demais para o teste");
  await page.getByRole("button", { name: "Salvar Alterações" }).click();
  await expect.poll(() => writes.length).toBe(1);
  await expect(page.getByText("Falha controlada ao salvar")).toHaveCount(1);
  await page.waitForTimeout(300);
  await expect(page.locator("[data-sonner-toast]")).toHaveCount(1);
});

// Edição com a disposição do detalhe e lápis no card da descrição (caso e orientação).
const telasDeEdicao = [
  { nome: "caso", url: "/casos/21/editar", lado: "card-responsaveis", abaixo: "card-clientes", antes: "card-dados" },
  { nome: "orientação", url: "/plantao/orientacoes-juridicas/41/editar", lado: "card-informacoes", abaixo: "card-partes", depois: "card-assistencias" },
];
for (const tela of telasDeEdicao)
  for (const largura of [390, 768, 1280])
    test(`${tela.nome}: edição na disposição do detalhe em ${largura} px`, async ({ page }) => {
      await page.setViewportSize({ width: largura, height: 900 });
      const { errors } = await setup(page);
      await page.goto(tela.url);
      await expect(editorDescricao(page)).toBeVisible();
      const caixa = (id) => page.getByTestId(id).boundingBox();
      const [desc, lado, abaixo] = await Promise.all([caixa("card-descricao"), caixa(tela.lado), caixa(tela.abaixo)]);
      if (largura < 768) {
        // Celular: uma coluna, descrição primeiro, tudo na largura da tela.
        expect(lado.y).toBeGreaterThan(desc.y + desc.height - 1);
        expect(Math.abs(lado.x - desc.x)).toBeLessThan(2);
        expect(Math.abs(lado.width - desc.width)).toBeLessThan(2);
      } else {
        // Descrição no topo, em duas das três colunas; o card ao lado começa na mesma altura.
        expect(Math.abs(lado.y - desc.y)).toBeLessThan(2);
        expect(lado.x).toBeGreaterThan(desc.x + desc.width - 1);
        expect(desc.width).toBeGreaterThan(lado.width * 1.8);
      }
      expect(abaixo.y).toBeGreaterThan(Math.max(desc.y + desc.height, lado.y + lado.height) - 1);
      // Caso: dados do caso no topo, onde o detalhe mostra área e situação (cabeçalho).
      if (tela.antes) expect((await caixa(tela.antes)).y + 1).toBeLessThan(desc.y);
      // Orientação: assistências encaminhadas depois das partes, como no detalhe, sem o botão de encaminhar.
      if (tela.depois) {
        expect((await caixa(tela.depois)).y).toBeGreaterThan(abaixo.y + abaixo.height - 1);
        await expect(page.getByTestId(tela.depois).getByRole("button", { name: /Encaminhar/ })).toHaveCount(0);
      }
      const larguraPagina = await page.evaluate(() => document.documentElement.scrollWidth);
      expect(larguraPagina).toBeLessThanOrEqual(largura);
      expect(errors).toEqual([]);
    });

const telasDeDetalhe = [
  { nome: "caso", url: "/casos/21", api: "/api/caso/21", chave: "caso" },
  { nome: "orientação", url: "/plantao/orientacoes-juridicas/41", api: "/api/orientacao_juridica/41", chave: "orientacao" },
];
for (const tela of telasDeDetalhe) {
  for (const largura of [390, 768, 1280])
    test(`${tela.nome}: lápis edita a descrição no próprio card em ${largura} px`, async ({ page }) => {
      await page.setViewportSize({ width: largura, height: 900 });
      const { db, writes, errors } = await setup(page);
      await page.goto(tela.url);
      const lapis = page.getByRole("button", { name: "Editar descrição" });
      await expect(lapis).toBeVisible();

      // Cancelar não grava e volta ao texto salvo.
      await lapis.click();
      const editor = editorDescricao(page);
      await expect(editor).toBeFocused();
      await page.keyboard.type(" alterado");
      await page.getByRole("button", { name: "Cancelar" }).click();
      await expect(editor).toHaveCount(0);
      await expect(lapis).toBeFocused();
      expect(writes).toEqual([]);

      // Salvar manda só a descrição pelo mesmo PUT da tela de edição.
      await lapis.click();
      await expect(editor).toBeFocused();
      await page.keyboard.press("Enter");
      await page.getByRole("toolbar", { name: "Formatação de Descrição" }).getByRole("button", { name: /Negrito/ }).click();
      await page.keyboard.type("Fato novo relevante");
      await page.getByRole("button", { name: "Salvar", exact: true }).click();
      await expect.poll(() => writes.length).toBe(1);
      expect(writes[0].path).toBe(tela.api);
      expect(Object.keys(writes[0].body)).toEqual(["descricao"]);
      expect(writes[0].body.descricao).toMatch(/original<\/p><p><strong>Fato novo relevante<\/strong><\/p>$/);
      await expect(editor).toHaveCount(0);
      await expect(page.locator(".texto-rico strong")).toHaveText("Fato novo relevante");
      expect(db[tela.chave].descricao).toBe(writes[0].body.descricao);
      const larguraPagina = await page.evaluate(() => document.documentElement.scrollWidth);
      expect(larguraPagina).toBeLessThanOrEqual(largura);
      expect(errors).toEqual([]);
    });

  test(`${tela.nome}: sem permissão de edição (todas as unidades) o lápis não aparece`, async ({ page }) => {
    const { errors } = await setupTodas(page);
    await page.goto(tela.url);
    await expect(page.getByRole("link", { name: "Editar", exact: true })).toHaveAttribute("aria-disabled", "true");
    await expect(page.locator(".texto-rico")).toContainText("original");
    await expect(page.getByRole("button", { name: "Editar descrição" })).toHaveCount(0);
    expect(errors).toEqual([]);
  });
}

test("caso: lápis com erro da API mantém o editor aberto e mostra a mensagem", async ({ page }) => {
  const { writes } = await setup(page, { failSave: true });
  await page.goto("/casos/21");
  await page.getByRole("button", { name: "Editar descrição" }).click();
  await page.keyboard.type(" mais");
  await page.getByRole("button", { name: "Salvar", exact: true }).click();
  await expect(page.getByText("Falha controlada ao salvar")).toBeVisible();
  await expect(editorDescricao(page)).toBeVisible();
  expect(writes).toHaveLength(1);
});

test("orientação: lápis recusa descrição com menos de 10 caracteres sem chamar a API", async ({ page }) => {
  const { writes } = await setup(page);
  await page.goto("/plantao/orientacoes-juridicas/41");
  await page.getByRole("button", { name: "Editar descrição" }).click();
  await editorDescricao(page).fill("curta");
  await page.getByRole("button", { name: "Salvar", exact: true }).click();
  await expect(page.getByText("Descrição deve ter pelo menos 10 caracteres")).toBeVisible();
  expect(writes).toEqual([]);
});

for (const tela of [
  { nome: "caso", url: (id) => `/casos/${id}`, api: (id) => `/api/caso/${id}`, base: caso },
  { nome: "orientação", url: (id) => `/plantao/orientacoes-juridicas/${id}`, api: (id) => `/api/orientacao_juridica/${id}`, base: orientacao },
])
  test(`${tela.nome}: rascunho do lápis não passa para outro registro na navegação`, async ({ page }) => {
    const { writes, errors } = await setup(page);
    const outro = { ...tela.base, id: 99, descricao: "<p>Descrição do outro registro</p>" };
    await page.route(`**${tela.api(99)}`, (r) =>
      r.request().method() === "PUT"
        ? (writes.push({ path: tela.api(99), body: r.request().postDataJSON() }),
          r.fulfill({ json: { success: true, data: { ...outro, ...r.request().postDataJSON() } } }))
        : r.fulfill({ json: { success: true, data: outro } }),
    );
    await page.goto(tela.url(tela.base.id));
    await page.getByRole("button", { name: "Editar descrição" }).click();
    await page.keyboard.type(" rascunho do primeiro");
    // Navegação SPA (link interno) com o editor aberto.
    await page.evaluate((href) => {
      const a = Object.assign(document.createElement("a"), { href, textContent: "ir" });
      document.body.append(a);
      a.click();
    }, tela.url(99));
    await expect(page).toHaveURL(new RegExp(`${tela.url(99)}$`));
    await expect(page.locator(".texto-rico")).toHaveText("Descrição do outro registro");
    await expect(editorDescricao(page)).toHaveCount(0);
    await page.getByRole("button", { name: "Editar descrição" }).click();
    await expect(editorDescricao(page)).toHaveText("Descrição do outro registro");
    await page.getByRole("button", { name: "Salvar", exact: true }).click();
    await expect.poll(() => writes.length).toBe(1);
    expect(writes[0]).toEqual({ path: tela.api(99), body: { descricao: "<p>Descrição do outro registro</p>" } });
    expect(errors).toEqual([]);
  });

test('documentos: em 390 px a linha de ações das fichas cabe na tela', async ({ page }) => {
  const declaracao = { tipo: 'declaracao_veracidade', titulo: 'Declaração de veracidade', descricao: '', donos: ['atendido', 'caso', 'processo'] };
  const { errors } = await setupDocumentos(page, { tipos: [tipoProcuracao, declaracao] });
  const processo = { id: 91, especie: 'Ação de alimentos com pedido liminar', numero: '0000001-00.2026.8.13.0000',
    id_caso: 21, unidade_id: 1, status: true, id_criado_por: 1, partes: [], etiquetas: [], total_publicacoes: 2 };
  await page.route('**/api/processos/91', r => r.fulfill({ json: { success: true, data: processo } }));
  await page.setViewportSize({ width: 390, height: 844 });
  for (const rota of ['/casos/21', '/processos/91', '/plantao/atendidos-assistidos/11']) {
    await page.goto(rota);
    const gerar = page.getByTestId('gerar-documento');
    await expect(gerar, rota).toBeVisible();
    const fichaCabe = await page.evaluate(() => {
      const fora = [...document.querySelectorAll('main button, main a')]
        .filter(el => el.offsetParent && el.getBoundingClientRect().right > window.innerWidth + 0.5)
        // Abas ficam num contêiner com rolagem horizontal própria: passar da tela ali é o esperado.
        .filter(el => ![...(function* (n) { while ((n = n.parentElement)) yield n; })(el)]
          .some(p => ['auto', 'scroll'].includes(getComputedStyle(p).overflowX)))
        .map(el => el.textContent.trim());
      return { fora, rola: document.documentElement.scrollWidth > window.innerWidth };
    });
    expect(fichaCabe, rota).toEqual({ fora: [], rola: false });
  }
  expect(errors).toEqual([]);
});

test('documentos: em 390 px o menu lateral fecha ao navegar, com Esc e com clique fora', async ({ page }) => {
  const { errors } = await setupDocumentos(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/casos');
  const abrir = page.getByRole('button', { name: 'Toggle Sidebar', exact: true }).first();
  const menu = page.locator('[data-sidebar=sidebar][data-mobile=true]');
  for (const [destino, url] of [['Documentos', /\/documentos$/], ['Sobre', /\/sobre$/]]) {
    await abrir.click();
    await expect(menu).toBeVisible();
    await menu.locator(`[data-sidebar=menu-button]`, { hasText: destino }).click();
    await expect(page).toHaveURL(url);
    await expect(menu).toBeHidden();
  }
  await abrir.click();
  await expect(menu).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();
  await abrir.click();
  await expect(menu).toBeVisible();
  await page.mouse.click(380, 400);
  await expect(menu).toBeHidden();
  expect(errors).toEqual([]);
});
