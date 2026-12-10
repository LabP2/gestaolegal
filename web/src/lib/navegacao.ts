import { goto, refreshAll } from '$app/navigation';
import { ehRotaPublica } from '#lib/utils/rotas.ts';

/** O pedaço da Navigation API usado aqui (`entries()` só lista entradas da mesma origem). */
type Historico = {
	currentEntry: { index: number; url: string | null } | null;
	entries(): { url: string | null }[];
};

function historico(): Historico | undefined {
	return (globalThis as { navigation?: Historico }).navigation;
}

/**
 * URL da tela anterior do app nesta aba, ou null quando não há: link aberto direto,
 * nova aba, navegador sem Navigation API, ou anterior do outro lado (login,
 * recuperação de senha, plataforma vs. sistema).
 */
export function telaAnterior(h: Historico | undefined = historico()): string | null {
	const atual = h?.currentEntry;
	if (!h || !atual?.url || atual.index < 1) return null;
	const anterior = h.entries()[atual.index - 1]?.url;
	if (!anterior) return null;
	const caminho = (url: string) => new URL(url).pathname;
	return ehRotaPublica(caminho(anterior)) === ehRotaPublica(caminho(atual.url)) ? anterior : null;
}

/** Voltar e Cancelar: tela anterior do app; sem ela, a listagem (`padrao`). */
export function voltar(padrao: string): Promise<void> {
	if (!telaAnterior()) return goto(padrao);
	history.back();
	return Promise.resolve();
}

let recarregarAoVoltar = false;

/**
 * Depois de salvar: segue para `destino` sem deixar o formulário no histórico.
 * Se a tela anterior já é o destino (abriu Editar no detalhe), volta a ela, com
 * os filtros que tinha, e recarrega os dados; senão troca o formulário pelo destino.
 */
export function aposSalvar(destino: string): Promise<void> {
	const anterior = telaAnterior();
	if (anterior && new URL(anterior).pathname === new URL(destino, anterior).pathname) {
		recarregarAoVoltar = true;
		history.back();
		return Promise.resolve();
	}
	return goto(destino, { replace: true, refreshAll: true });
}

/** Registrado no layout raiz com `afterNavigate`. */
export function aoNavegar({ type }: { type: string }): Promise<void> | void {
	if (!recarregarAoVoltar || type !== 'popstate') return;
	recarregarAoVoltar = false;
	return refreshAll();
}
