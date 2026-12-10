// Atalho "Cadastrar novo atendido" (orientação): o cadastro deixa aqui o atendido criado
// para a tela de onde veio, que o associa ao voltar. sessionStorage: por aba e sobrevive
// a recarregar a página no meio do cadastro.
type AtendidoNovo = { id: number; nome: string };

const chave = (tela: string) => `atendido-novo:${tela}`;

export function entregarAtendidoNovo(tela: string, { id, nome }: AtendidoNovo): void {
	try {
		sessionStorage.setItem(chave(tela), JSON.stringify({ id, nome }));
	} catch {
		// Sem armazenamento, o atendido fica criado e o usuário o adiciona pela busca.
	}
}

/** Lê e apaga: o atendido é associado uma vez só. */
export function receberAtendidoNovo(tela: string): AtendidoNovo | null {
	try {
		const valor = sessionStorage.getItem(chave(tela));
		sessionStorage.removeItem(chave(tela));
		return valor ? JSON.parse(valor) : null;
	} catch {
		return null;
	}
}
