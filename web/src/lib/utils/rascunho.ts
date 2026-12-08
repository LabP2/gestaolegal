/**
 * Rascunho local de formulário (issue #326): o que foi digitado e ainda não
 * foi salvo sobrevive a sessão vencida (401), F5 ou aba fechada.
 *
 * Fica no localStorage deste navegador, por NPJ (sigla do tenant), usuário e
 * tela. Contém dados pessoais de atendidos: expira em 7 dias, some ao salvar,
 * ao cancelar, ao descartar e no "Sair". Senhas e arquivos nunca entram.
 */

export const PREFIXO_RASCUNHO = 'gl:rascunho:v1:';
export const VALIDADE_RASCUNHO_MS = 7 * 24 * 60 * 60 * 1000;

export type DonoRascunho = { tenant: string; usuario: number };
export type RascunhoGuardado<T = Record<string, unknown>> = { dados: T; salvoEm: number };

function armazenamento(): Storage | null {
	try {
		return typeof localStorage === 'undefined' ? null : localStorage;
	} catch {
		return null; // navegador com armazenamento bloqueado
	}
}

const prefixoDono = (dono: DonoRascunho) =>
	`${PREFIXO_RASCUNHO}${encodeURIComponent(dono.tenant)}:${dono.usuario}:`;

/** Chave de um formulário: dono + rota + nome do formulário (com o id do registro, se houver). */
export function chaveRascunho(dono: DonoRascunho, rota: string, nome: string): string {
	return `${prefixoDono(dono)}${rota}#${nome}`;
}

// Campos de arquivo saem por completo, mesmo vazios (`arquivos: []`).
const CAMPO_EXCLUIDO = /senha|password|arquivo|anexo/i;

function ehArquivo(valor: unknown): boolean {
	return (
		(typeof Blob !== 'undefined' && valor instanceof Blob) ||
		(typeof FileList !== 'undefined' && valor instanceof FileList)
	);
}

/** Cópia sem campos de senha/arquivo e sem arquivos (em qualquer nível). */
export function semSenhasNemArquivos(valor: unknown): unknown {
	if (ehArquivo(valor)) return undefined;
	if (Array.isArray(valor))
		return valor.filter((item) => !ehArquivo(item)).map(semSenhasNemArquivos);
	if (valor && typeof valor === 'object' && !(valor instanceof Date)) {
		const limpo: Record<string, unknown> = {};
		for (const [campo, item] of Object.entries(valor)) {
			if (CAMPO_EXCLUIDO.test(campo) || ehArquivo(item)) continue;
			limpo[campo] = semSenhasNemArquivos(item);
		}
		return limpo;
	}
	return valor;
}

export function salvarRascunho(chave: string, dados: unknown, agora = Date.now()): void {
	try {
		armazenamento()?.setItem(
			chave,
			JSON.stringify({ dados: semSenhasNemArquivos(dados), salvoEm: agora })
		);
	} catch {
		// Cota cheia ou armazenamento bloqueado: o formulário segue funcionando sem rascunho.
	}
}

export function lerRascunho<T = Record<string, unknown>>(
	chave: string,
	agora = Date.now()
): RascunhoGuardado<T> | null {
	try {
		const bruto = armazenamento()?.getItem(chave);
		if (!bruto) return null;
		const guardado = JSON.parse(bruto) as RascunhoGuardado<T>;
		if (
			typeof guardado?.salvoEm !== 'number' ||
			agora - guardado.salvoEm > VALIDADE_RASCUNHO_MS ||
			!guardado.dados ||
			typeof guardado.dados !== 'object'
		) {
			apagarRascunho(chave);
			return null;
		}
		return guardado;
	} catch {
		apagarRascunho(chave);
		return null;
	}
}

export function apagarRascunho(chave: string): void {
	try {
		armazenamento()?.removeItem(chave);
	} catch {
		// nada a fazer
	}
}

function chavesDeRascunho(comecaCom = PREFIXO_RASCUNHO): string[] {
	const store = armazenamento();
	if (!store) return [];
	const chaves: string[] = [];
	for (let i = 0; i < store.length; i++) {
		const chave = store.key(i);
		if (chave?.startsWith(comecaCom)) chaves.push(chave);
	}
	return chaves;
}

/** Apaga os rascunhos vencidos de qualquer usuário deste navegador. */
export function limparRascunhosExpirados(agora = Date.now()): void {
	try {
		for (const chave of chavesDeRascunho()) lerRascunho(chave, agora);
	} catch {
		// nada a fazer
	}
}

/** Logout explícito: apaga todos os rascunhos do usuário neste NPJ. */
export function limparRascunhosDoUsuario(dono: DonoRascunho): void {
	try {
		for (const chave of chavesDeRascunho(prefixoDono(dono))) apagarRascunho(chave);
	} catch {
		// nada a fazer
	}
}
