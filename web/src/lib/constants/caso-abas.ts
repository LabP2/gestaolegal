/** Abas do detalhe do caso (`/casos/:id?aba=`). A primeira é a padrão. */
export const ABAS_CASO = [
	{ id: 'caso', nome: 'Caso' },
	{ id: 'processos', nome: 'Processos' },
	{ id: 'arquivos', nome: 'Arquivos' },
	{ id: 'eventos', nome: 'Eventos' },
	{ id: 'lembretes', nome: 'Lembretes' },
	{ id: 'historico', nome: 'Histórico' },
	{ id: 'auditoria', nome: 'Auditoria' }
] as const;

export type AbaCaso = (typeof ABAS_CASO)[number]['id'];

/** Valor da query normalizado: ausente ou desconhecido vira a aba padrão. */
export function abaCaso(valor: string | null | undefined): AbaCaso {
	return ABAS_CASO.find((aba) => aba.id === valor)?.id ?? 'caso';
}

/** Sufixo `?aba=` para voltar ao caso; vazio na aba padrão. */
export function sufixoAba(valor: string | null | undefined): string {
	const aba = abaCaso(valor);
	return aba === 'caso' ? '' : `?aba=${aba}`;
}
