/** Publicações do DJEN (docs/plano-djen.md, §5). Contrato: revisão humana. */

export type SituacaoPublicacao = 'vinculada' | 'pendente' | 'descartada';

export const SITUACAO_PUBLICACAO_LABEL: Record<SituacaoPublicacao, string> = {
	vinculada: 'Importado',
	pendente: 'Não analisado',
	descartada: 'Descartado'
};

/** Papéis que veem a caixa "Sem caso" e podem vincular ou descartar (§7). */
export const DJEN_PAPEIS_GESTAO = ['admin', 'prof', 'orient'];

/** Linha de `GET /api/djen/publicacoes`. */
export interface PublicacaoListItem {
	id: number;
	data_disponibilizacao: string;
	numero_processo: string;
	numero_processo_mascara: string | null;
	situacao: SituacaoPublicacao;
	/** Falso = publicação cancelada no DJEN. */
	ativo: boolean;
	sigla_tribunal: string | null;
	nome_orgao: string | null;
	tipo_comunicacao: string | null;
	tipo_documento: string | null;
	nome_classe: string | null;
	id_processo: number | null;
	id_caso: number | null;
	oab_origem: string | null;
	resumo: string | null;
}

export interface DestinatarioPublicacao {
	nome: string | null;
	/** A = ativo, P = passivo. */
	polo: string | null;
}

export interface AdvogadoPublicacao {
	nome: string | null;
	numero_oab: string | null;
	uf_oab: string | null;
}

/** `GET /api/djen/publicacoes/<id>`. O HTML original nunca vem: só o filtrado. */
export interface Publicacao extends Omit<PublicacaoListItem, 'resumo'> {
	origens?: OrigemPublicacao[];
	id_djen: number;
	hash: string | null;
	link: string | null;
	link_certidao: string | null;
	motivo_cancelamento: string | null;
	unidade_id: number;
	capturada_em: string;
	atualizada_em: string | null;
	data_situacao: string | null;
	id_vinculado_por: number | null;
	destinatarios: DestinatarioPublicacao[];
	advogados: AdvogadoPublicacao[];
	/** HTML filtrado no backend (nh3, lista restrita de tags, sem atributos). */
	texto_html_seguro: string;
	pode_vincular: boolean;
}

export interface SincronizacaoDjen {
	id: number;
	inicio: string;
	fim: string | null;
	status: 'ok' | 'parcial' | 'erro';
	novas: number;
	atualizadas: number;
	vinculadas: number;
	mensagem: string | null;
}

/** `GET /api/djen/status`. */
export interface StatusDjen {
	ultima: SincronizacaoDjen | null;
	/** Mais de 2 dias úteis sem sincronizar (ou nunca sincronizou). */
	atrasada: boolean;
	/** Parâmetros da rotina neste servidor (DJEN_JANELA_DIAS, DJEN_MAX_PROCESSOS). */
	rotina: { janela_dias: number; max_processos: number };
	filtros: { tribunais: string[]; tipos: string[] };
}

/** `POST /api/processos/<id>/djen/buscar`. */
export interface BuscaProcessoDjen {
	novas: number;
	atualizadas: number;
	vinculadas: number;
	djen_consultado_em: string | null;
}

/** Linha de `GET /api/djen/oabs` (só admin). */
export interface OabMonitorada {
	id: number;
	numero_oab: string;
	uf_oab: string;
	/** `numero/UF`, como fica em `oab_origem` das publicações. */
	rotulo: string;
	ativo: boolean;
	unidade_id: number;
	unidade_nome: string | null;
	id_usuario: number | null;
	usuario_nome: string | null;
	criado_em: string;
	id_criado_por: number | null;
}

/** Corpo de `POST /api/djen/oabs` e `PUT /api/djen/oabs/<id>`. */
export interface OabMonitoradaInput {
	numero_oab?: string;
	uf_oab?: string;
	id_usuario?: number | null;
	unidade_id?: number;
	ativo?: boolean;
}

/** `GET /api/djen/oabs/sugestoes`: `usuarios.oab` reconhecível. */
export interface SugestaoOab {
	id_usuario: number;
	nome: string;
	urole: string;
	/** Texto livre do cadastro do usuário. */
	oab: string;
	numero_oab: string;
	uf_oab: string;
	cadastrada: boolean;
}

/** Item de `GET /api/djen/busca-parte`: consulta direta, nada gravado. */
export interface ItemBuscaParte {
	id_djen: number;
	data_disponibilizacao: string;
	numero_processo: string;
	numero_processo_mascara: string | null;
	sigla_tribunal: string | null;
	nome_orgao: string | null;
	tipo_comunicacao: string | null;
	tipo_documento: string | null;
	nome_classe: string | null;
	destinatarios: DestinatarioPublicacao[];
	resumo: string | null;
	link: string | null;
	ativo: boolean;
	/** A publicação já está gravada neste NPJ. */
	ja_no_banco: boolean;
	/** Id local, quando já gravada na unidade ativa. */
	publicacao_id: number | null;
	/** Processo da unidade com o mesmo número, se houver. */
	processo_id: number | null;
	processo_id_caso: number | null;
	/** Rótulo no banco de exemplos; nulo = ainda sem exemplo. */
	rotulo: RotuloExemplo | null;
}

export interface ResultadoBuscaParte {
	items: ItemBuscaParte[];
	total: number;
	/** O DJEN tinha mais resultados que o limite da busca. */
	truncado: boolean;
	nomes: string[];
	de: string;
	ate: string;
	tribunais: string[];
}

/** `POST /api/djen/busca-parte/importar`. */
export interface ImportacaoBuscaParte {
	novas: number;
	atualizadas: number;
	vinculadas: number;
	processos_criados: number[];
	nao_encontradas: number[];
	/** Parte criada por `parte_nova` neste envio; nula se nenhuma foi criada. */
	id_parte: number | null;
}

/** Rótulo da publicação no acervo (`djen_classificacoes`). */
export type RotuloExemplo = 'relevante' | 'irrelevante' | 'nao_classificado';

export const ROTULO_EXEMPLO_LABEL: Record<RotuloExemplo, string> = {
	relevante: 'Relevante',
	irrelevante: 'Irrelevante',
	nao_classificado: 'Não analisado'
};

export type OrigemExemplo =
	| 'busca_parte'
	| 'vinculo_manual'
	| 'vinculo_automatico'
	| 'descarte'
	| 'classificacao'
	| 'captura';

export const ORIGEM_EXEMPLO_LABEL: Record<OrigemExemplo, string> = {
	busca_parte: 'Busca por parte',
	vinculo_manual: 'Vínculo manual',
	vinculo_automatico: 'Vínculo automático',
	descarte: 'Descarte',
	classificacao: 'Classificação manual',
	captura: 'Ainda não classificada'
};

/** `GET /api/djen/exemplos/resumo` (só admin). */
export interface ResumoExemplos {
	total: number;
	por_rotulo: Record<RotuloExemplo, number>;
	por_origem: Partial<Record<OrigemExemplo, number>>;
	/** Exemplos que ainda guardam o texto (antes da retenção). */
	com_texto: number;
	/** Dias, contados do rótulo, até o texto dos rotulados ser apagado. */
	retencao_dias: number | null;
	/** Dias até as não revisadas serem apagadas. */
	retencao_nao_revisadas_dias: number | null;
}

/** Período máximo da busca por parte, em dias. */
export const BUSCA_PARTE_MAX_DIAS = 30;

export interface OrigemPublicacao {
	tipo: 'nome' | 'oab' | 'processo';
	valor: string;
	automatica: boolean;
	/** Deduzida para o acervo anterior ao registro da origem. */
	estimada: boolean;
}
export interface ParteSugerida {
	id_parte: number;
	id_atendido: number | null;
	nome: string;
	/** A origem da publicação foi deduzida (acervo anterior ao registro da origem). */
	estimada: boolean;
}
export interface AcervoItem {
	origens?: OrigemPublicacao[];
	partes_com_polo?: DestinatarioPublicacao[];
	partes?: string[];
	atendidos_sugeridos?: { id: number; nome: string }[];
	/** Partes com variação igual ao nome monitorado que trouxe a publicação. */
	partes_sugeridas?: ParteSugerida[];
	/** Só com modelo ativo na unidade e publicação ainda não decidida; null: sem sugestão. */
	sugestao?: SugestaoPublicacao;
	id: number;
	id_djen: number;
	numero_processo: string;
	data_disponibilizacao: string;
	sigla_tribunal: string | null;
	nome_orgao: string | null;
	resumo: string | null;
	texto_plano?: string | null;
	rotulo: RotuloExemplo;
	origem: string;
	situacao: string;
	comunicacao_id: number | null;
	id_processo: number | null;
	id_caso: number | null;
	/** Há um processo ativo da unidade com este número (a importação dispensa parte). */
	processo_cadastrado?: boolean;
}
export type SugestaoPublicacao = 'interessa' | 'nao_interessa' | null;
export interface AcervoPagina {
	/** `ativa`: há modelo na unidade; `atualizando`: o worker ainda pontua publicações. */
	sugestao?: { ativa: boolean; atualizando: boolean };
	/** Nomes e OABs que já trouxeram publicações à unidade (filtro). */
	origens?: Pick<OrigemPublicacao, 'tipo' | 'valor'>[];
	items: AcervoItem[];
	total: number;
	page: number;
	per_page: number;
}
export interface AcervoDetalhe extends Omit<Partial<Publicacao>, 'situacao'> {
	situacao?: string;
	comunicacao_id?: number | null;
	link?: string | null;
	link_certidao?: string | null;
	id: number;
	id_djen: number;
	texto_plano: string | null;
	rotulo: RotuloExemplo;
	historico: {
		rotulo_anterior: RotuloExemplo;
		rotulo: RotuloExemplo;
		origem: string;
		id_rotulado_por: number | null;
		rotulado_em: string;
	}[];
}

export type Monitoramento = {
	processo_id?: number | null;
	id: number;
	tipo: 'oab' | 'parte' | 'processo';
	valor: string;
	tribunais: string[];
	ativo: boolean;
	automatico: boolean;
	unidade_id: number;
	ultimo_sucesso: string | null;
	/** Só no monitor por nome: a parte vinculada (`id_parte` do monitor), ou null. */
	parte?: ParteVinculada | null;
};
/** Parte do vínculo, ativa ou não; `nome` nulo: atendido de outra unidade. */
export type ParteVinculada = { id_parte: number; nome: string | null; ativo: boolean };
type ContagemPorTipo = Record<Monitoramento['tipo'], number>;
export type PaginaMonitoramentos = {
	items: Monitoramento[];
	total: number;
	page: number;
	per_page: number;
	totais: ContagemPorTipo;
	ativos: ContagemPorTipo;
};
export type LogMonitoramento = {
	duracao_segundos: number | null;
	id: number;
	origem: string;
	modo: string;
	inicio: string;
	fim: string | null;
	status: string;
	unidade_id: number;
	execucao_id: number | null;
	parametros: Record<string, string | number | null>;
	encontradas: number;
	novas: number;
	mensagem: string | null;
};
export type LogsMonitoramento = {
	agendamento?: { habilitado: boolean; janela_dias: number; janela_diurna_dias: number };
	items: LogMonitoramento[];
	total: number;
	page: number;
	per_page: number;
	retencao_dias: number;
};

export type ExecucaoMonitoramento = {
	id: number;
	inicio: string;
	fim: string | null;
	duracao_segundos: number | null;
	status: string;
	janela_dias: number | null;
	novas: number;
	atualizadas: number;
	vinculadas: number;
	consultas: Record<string, number>;
	mensagem: string | null;
};
export type ExecucoesMonitoramento = {
	items: ExecucaoMonitoramento[];
	total: number;
	page: number;
	per_page: number;
	retencao_dias: number;
};

/** Medidas de um grupo: matriz e frações com denominador (`poucos`: precisão ou cobertura com denominador abaixo de 20). */
export interface MedidasSugestao {
	n: number;
	interessa: number;
	nao_interessa: number;
	vp: number;
	fp: number;
	fn: number;
	vn: number;
	precisao: { acertos: number; de: number };
	cobertura: { acertos: number; de: number };
	poucos: boolean;
}
export interface ContagensSugestao {
	exemplos: number;
	interessa: number;
	nao_interessa: number;
	processos: number;
	processos_interessa: number;
	processos_nao_interessa: number;
	humanos_interessa: number;
	humanos_nao_interessa: number;
}
export interface FaltaSugestao {
	chave: string;
	descricao: string;
	atual: number;
	minimo: number;
}
export interface TesteDataSugestao {
	disponivel: boolean;
	motivo?: string;
	corte: string | null;
	ate: string | null;
	treino: number;
	teste: number;
	retirados_do_teste: number;
	todos?: MedidasSugestao;
	humanos?: MedidasSugestao;
}
/** `metricas` do treino concluído (docs/plano-djen-sugestao-relevancia.md, 5). */
export interface MetricasSugestao {
	algoritmo: string;
	contagens: ContagensSugestao;
	excluidos: Record<string, number>;
	fatias: {
		maior_processo_antes: number;
		maior_processo_depois: number;
		acima_do_teto_por_humanos?: number;
	};
	origens: Record<string, number>;
	vias: Record<string, number>;
	exatidao: Record<string, number>;
	avaliacao: {
		principal: MedidasSugestao;
		referencia_sempre_interessa: Pick<MedidasSugestao, 'precisao' | 'cobertura'>;
		automatico: MedidasSugestao;
		processo_cita_nome: MedidasSugestao;
		por_via: Record<string, MedidasSugestao>;
		por_origem: Record<string, MedidasSugestao>;
		por_exatidao: Record<string, MedidasSugestao>;
		todos: MedidasSugestao;
	};
	por_data: TesteDataSugestao;
	concordancia: { decisoes: number; coincidiram: number };
	avisos: string[];
}
export interface TreinoSugestao {
	id: number;
	motivo: 'manual' | 'automatico';
	status: 'na_fila' | 'executando' | 'concluido' | 'insuficiente' | 'erro';
	etapa: string;
	etapas_concluidas: number;
	solicitado_em: string;
	iniciado_em: string | null;
	finalizado_em: string | null;
	logs: { horario: string; etapa: string; mensagem: string }[];
	metricas:
		| (Partial<MetricasSugestao> & {
				insuficiente?: Partial<ContagensSugestao> & { faltam?: FaltaSugestao[] };
		  })
		| null;
	erro: string | null;
}
/** `GET /api/djen/sugestao`. */
export interface SituacaoSugestao {
	modelo: { id: number; criado_em: string; treino_id: number; metricas: MetricasSugestao } | null;
	treino_ativo: TreinoSugestao | null;
	treinos: TreinoSugestao[];
	contagens: ContagensSugestao;
	faltam: FaltaSugestao[];
	minimos: Record<string, number>;
	/** Decisões de pessoas desde a última tentativa; null antes da primeira. */
	decisoes_novas: number | null;
	n_retreino: number;
	atualizacao: { total: number; feitas: number } | null;
}
