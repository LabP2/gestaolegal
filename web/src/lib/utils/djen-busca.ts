import { api } from '#lib/api-client.ts';
import { ApiException } from '#lib/types/index.ts';

/** Resposta de POST djen/monitoramentos/buscar: uma por tribunal consultado. */
export type ResultadoBusca = {
	status: string;
	encontradas: number;
	novas?: number;
	vinculadas?: number;
	teto_atingido?: boolean;
};

export type ResumoBusca = {
	encontradas: number;
	novas: number;
	vinculadas: number;
	/** Períodos [de, ate] que falharam ou vieram incompletos. */
	falhas: [string, string][];
	teto: boolean;
	/** Alguma consulta falhou sem trazer nada. */
	erro: boolean;
};

/**
 * Resumo de uma busca manual no DJEN: o que é novo, o que já estava no acervo e
 * os vínculos feitos nesta busca. `vinculadas` conta só vínculos novos: uma
 * publicação já vinculada antes não entra nele. Com falha, nunca afirma ausência.
 */
export function resumoBuscaDjen(
	r: {
		encontradas: number;
		novas: number;
		vinculadas: number;
		falhas?: unknown[];
		erro?: boolean;
	},
	tribunais: string[]
): string {
	const { encontradas, novas, vinculadas } = r;
	const incompleto = !!r.falhas?.length || !!r.erro;
	if (encontradas === 0) {
		if (incompleto)
			return 'A consulta não foi concluída: não dá para afirmar que não há publicações. Repita a busca.';
		return tribunais.length
			? `Nenhuma publicação em ${tribunais.join(', ')} no período. Tente com todos os tribunais.`
			: 'Nenhuma publicação no período.';
	}
	const ja = encontradas - novas;
	const texto = [
		`${encontradas} ${encontradas === 1 ? 'publicação encontrada' : 'publicações encontradas'}`,
		`${novas} ${novas === 1 ? 'nova' : 'novas'} no acervo`,
		`${ja} ${ja === 1 ? 'já estava' : 'já estavam'} lá`,
		vinculadas
			? `${vinculadas} ${vinculadas === 1 ? 'vinculada' : 'vinculadas'} a processo nesta busca.`
			: 'nenhum vínculo novo com processo nesta busca.'
	].join(', ');
	return incompleto ? `${texto} Resultado incompleto: parte da consulta falhou.` : texto;
}

/** Período máximo de uma busca fatiada (dois anos). */
export const MAX_DIAS_BUSCA_JANELAS = 731;
const DIA = 86_400_000;
const iso = (d: Date) => d.toISOString().slice(0, 10);

/** O DJEN aceita até 30 dias por consulta: o período é fatiado em janelas. */
export function janelasBusca(de: string, ate: string): [string, string][] {
	const fim = new Date(`${ate}T00:00:00Z`).getTime();
	const lista: [string, string][] = [];
	for (let c = new Date(`${de}T00:00:00Z`).getTime(); c <= fim; c += 30 * DIA)
		lista.push([iso(new Date(c)), iso(new Date(Math.min(fim, c + 29 * DIA)))]);
	return lista;
}

/** Erro do período escolhido para a busca fatiada, ou '' quando ele vale. */
export function erroPeriodoBusca(de: string, ate: string): string {
	if (!de || !ate) return 'Informe o início e o fim do período.';
	if (de > ate) return 'O fim do período vem antes do início.';
	if ((new Date(ate).getTime() - new Date(de).getTime()) / DIA >= MAX_DIAS_BUSCA_JANELAS)
		return 'Período de até dois anos por busca.';
	return '';
}

/** 1º de janeiro do ano corrente e hoje, no fuso do navegador. */
export function periodoPadraoBusca(): { de: string; ate: string } {
	const hoje = new Date();
	return { de: `${hoje.getFullYear()}-01-01`, ate: hoje.toLocaleDateString('en-CA') };
}

/**
 * Consulta uma janela por vez e soma os resultados. Uma janela que falha não
 * interrompe as outras: vai para `falhas`, para repetir só ela.
 */
export async function buscarPorJanelas(
	pedido: Record<string, unknown>,
	janelas: [string, string][],
	aoAvancar: (indice: number, janela: [string, string]) => void,
	aoFalhar: (janela: [string, string], erro: unknown) => void
): Promise<ResumoBusca> {
	const total: ResumoBusca = {
		encontradas: 0,
		novas: 0,
		vinculadas: 0,
		falhas: [],
		teto: false,
		erro: false
	};
	for (const [indice, [de, ate]] of janelas.entries()) {
		aoAvancar(indice, [de, ate]);
		try {
			const r = await api.post<ResultadoBusca[]>('djen/monitoramentos/buscar', {
				...pedido,
				de,
				ate
			});
			somar(total, r);
			if (r.some((x) => x.status !== 'ok')) total.falhas.push([de, ate]);
		} catch (erro) {
			total.falhas.push([de, ate]);
			total.erro = true;
			aoFalhar([de, ate], erro);
		}
	}
	return total;
}

export function somar(total: ResumoBusca, resultados: ResultadoBusca[]) {
	total.encontradas += resultados.reduce((n, r) => n + r.encontradas, 0);
	total.novas += resultados.reduce((n, r) => n + (r.novas ?? 0), 0);
	total.vinculadas += resultados.reduce((n, r) => n + (r.vinculadas ?? 0), 0);
	total.teto ||= resultados.some((r) => r.teto_atingido);
	total.erro ||= resultados.some((r) => r.status === 'erro');
}

/** Horários da varredura automática (Brasília); o cron no host segue o README. */
export const HORARIOS_VARREDURA = [4, 10, 16];

/**
 * "hoje às 10h" ou "amanhã às 04h": o próximo horário programado da varredura
 * a partir de `agora`. É previsão: o agendador roda nesse horário, mas não há
 * confirmação de que rodará.
 */
export function proximaVarredura(agora = new Date()): string {
	const partes = new Intl.DateTimeFormat('en-GB', {
		timeZone: 'America/Sao_Paulo',
		hour: '2-digit',
		minute: '2-digit',
		hourCycle: 'h23'
	}).formatToParts(agora);
	const valor = (tipo: string) => Number(partes.find((p) => p.type === tipo)?.value);
	const minutos = valor('hour') * 60 + valor('minute');
	const hoje = HORARIOS_VARREDURA.find((h) => h * 60 > minutos);
	const hora = (h: number) => `${String(h).padStart(2, '0')}h`;
	return hoje === undefined ? `amanhã às ${hora(HORARIOS_VARREDURA[0])}` : `hoje às ${hora(hoje)}`;
}

/**
 * Link do acervo com os mesmos critérios da busca: identificação, tribunais e
 * período (sem período no histórico completo de processo).
 */
export function linkAcervoBusca(b: {
	tipo: 'parte' | 'oab' | 'processo';
	valor: string;
	tribunais: string[];
	de?: string;
	ate?: string;
}): string {
	const p = new URLSearchParams();
	if (b.tipo === 'parte') p.set('nome_parte', b.valor);
	else if (b.tipo === 'oab') p.set('oab', b.valor);
	else p.set('numero_processo', b.valor.replace(/\D/g, ''));
	b.tribunais.forEach((t) => p.append('tribunal', t));
	if (b.de) p.set('inicio', b.de);
	if (b.ate) p.set('fim', b.ate);
	return `/djen?${p}`;
}

export type ResumoHistorico = { texto: string; rotinaEmExecucao: boolean };

/**
 * Depois de importar: busca o histórico completo de cada processo criado, um por
 * vez, sem esperar a rotina das 04h. Para na primeira falha; o que não foi
 * buscado continua pendente e entra na rotina. Com a rotina do DJEN rodando
 * (`DJEN_EM_EXECUCAO`), o resumo diz isso e conta o que ficou para ela.
 * `signal` (a tela saiu) cancela a requisição em curso e não envia as seguintes;
 * nesse caso não há resumo, porque a tela já não está lá.
 */
export async function buscarHistoricoDosCriados(
	ids: number[],
	progresso: (texto: string) => void,
	signal: AbortSignal
): Promise<ResumoHistorico | null> {
	if (!ids.length) return null;
	let buscados = 0;
	let rotinaEmExecucao = false;
	for (const id of ids) {
		if (signal.aborted) return null;
		progresso(`Buscando o histórico completo do processo criado ${buscados + 1} de ${ids.length}.`);
		try {
			await api.post(`processos/${id}/djen/buscar`, undefined, { signal });
		} catch (erro) {
			if (signal.aborted) return null;
			rotinaEmExecucao = erro instanceof ApiException && erro.code === 'DJEN_EM_EXECUCAO';
			break;
		}
		buscados++;
	}
	const pendentes = ids.length - buscados;
	const buscadoEm = `Histórico completo buscado em ${buscados} de ${ids.length} processo(s) criado(s)`;
	if (rotinaEmExecucao) {
		return {
			rotinaEmExecucao,
			texto:
				`A rotina do DJEN está em execução agora: ${pendentes} processo(s) criado(s) ` +
				`${pendentes === 1 ? 'ficou' : 'ficaram'} para ela. ${buscadoEm}.`
		};
	}
	return {
		rotinaEmExecucao,
		texto:
			buscadoEm +
			(pendentes
				? `; ${pendentes} ${pendentes === 1 ? 'ficou' : 'ficaram'} para a rotina das 04h.`
				: '.')
	};
}

export const AVISO_HISTORICO =
	'Se sair desta página, os processos que faltarem ficam para a rotina das 04h.';

/** O botão que tinha o foco sumiu ou ficou desabilitado: leva o foco para `alvo`. */
export function manterFoco(alvo: HTMLElement | undefined) {
	if (alvo && (!document.activeElement || document.activeElement === document.body)) alvo.focus();
}
