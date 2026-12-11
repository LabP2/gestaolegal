import { goto } from '$app/navigation';
import { toast } from 'svelte-sonner';
import { api } from '#lib/api-client.ts';
import { naoLidas } from '#lib/stores/notificacoes.ts';
import { destinoDaNotificacao, type Notificacao } from '#lib/types/index.ts';
import { mensagemDeErro } from '#lib/utils/erros.ts';

/** Quantas notificações cada aba do painel do sino mostra. */
export const LIMITE_PAINEL = 20;

/** Relê o total de não lidas do sino. */
export async function atualizarContador() {
	try {
		const d = await api.get<{ total: number }>('notificacao/nao-lidas');
		naoLidas.set(d.total);
	} catch {
		/* sem rede ou sessão expirada: mantém o valor anterior */
	}
}

/** As mais recentes ativas, só lidas ou só não lidas (abas do painel). */
export async function listarPorLeitura(lida: boolean): Promise<Notificacao[]> {
	const d = await api.get<{ items: Notificacao[] }>(
		`notificacao/?lida=${lida ? 'sim' : 'nao'}&per_page=${LIMITE_PAINEL}`
	);
	return d.items;
}

/** Marca como lida ou não lida e atualiza o sino. Devolve se gravou. */
export async function marcarLeitura(n: Notificacao, lida: boolean): Promise<boolean> {
	if (n.lida === lida) return false;
	try {
		await api.patch(`notificacao/${n.id}/lida`, { lida });
		n.lida = lida;
		await atualizarContador();
		return true;
	} catch (err) {
		toast.error(
			mensagemDeErro(err, lida ? 'Erro ao marcar como lida' : 'Erro ao marcar como não lida')
		);
		return false;
	}
}

/** Marca todas as ativas como lidas e atualiza o sino. Devolve se gravou. */
export async function marcarTodasLidas(): Promise<boolean> {
	try {
		await api.patch('notificacao/lidas');
		toast.success('Todas as notificações foram marcadas como lidas');
		await atualizarContador();
		return true;
	} catch (err) {
		toast.error(mensagemDeErro(err, 'Erro ao marcar notificações'));
		return false;
	}
}

/** Marca como lida e leva à origem da notificação, se ela tiver uma. */
export async function abrirNotificacao(n: Notificacao) {
	await marcarLeitura(n, true);
	const destino = destinoDaNotificacao(n);
	if (destino) await goto(destino);
}
