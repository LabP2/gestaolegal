// API response types
export type { ApiResponse, ApiError } from './api-response';
export { ApiException } from './api-response';

// Domain types
export type { Ambiente } from './ambiente';
export type {
	ContatoResponsavel,
	Me,
	TenantIdentificacao,
	User,
	UserOption,
	UsuarioResumo
} from './user';
export type { OrientacaoJuridica } from './orientacao-juridica';
export type {
	AssistenciaJudiciaria,
	ListAssistenciaJudiciaria,
	OrientacaoResumo
} from './assistencia-judiciaria';
export type { Lembrete } from './lembrete';
export type { Historico } from './historico';
export type { Roteiro } from './roteiro';
export type { Arquivo, ListArquivo } from './arquivo';
export type { Notificacao, FiltroArquivadas } from './notificacao';
export { destinoDaNotificacao, FILTROS_ARQUIVADAS } from './notificacao';
export { ARQUIVO_PAPEIS_EDITAM, ARQUIVO_PAPEIS_EXCLUEM } from './arquivo';
export type { Atendido, ListAtendido, AtendidoNome, AtendidoSimplificadoInput } from './atendido';
export type { Paginated, PaginationMeta } from './paginated';
export type { Endereco } from './endereco';
export type { Unidade } from './unidade';
export type { ArquivoCaso, Caso, ListCaso, PastaCaso } from './caso';
export type {
	Carga,
	Dashboard,
	Distribuicao,
	PapelCarga,
	QuantidadePorArea,
	Serie
} from './dashboard';
export { DASHBOARD_PAPEIS, PERFIL_PAPEIS } from './dashboard';
export { CASO_PAPEIS_ANEXAM, CASO_PAPEIS_GEREM_ANEXOS } from './caso';
export type {
	Processo,
	ListProcesso,
	ProcessoCreateInput,
	ProcessoUpdateInput,
	PoloParte,
	LadoParte,
	ParteProcesso,
	ParteVinculoInput,
	ProcessoDetalhe,
	ProcessoListItem,
	PaginaProcessos,
	ProcessoSemCasoInput
} from './processo';
export { POLO_PARTE_LABEL, LADO_PARTE_LABEL, PROCESSO_PAPEIS_SEM_CASO } from './processo';
export type {
	TipoParte,
	Parte,
	ParteCandidata,
	AvisoParte,
	ParteConferida,
	ParteNovaInput,
	AuditoriaParte,
	ParteCreateInput,
	ParteUpdateInput,
	ParteListaItem,
	PaginaPartes,
	ProcessosDaParte
} from './parte';
export { TIPO_PARTE_LABEL } from './parte';
export type { SearchResultGroup, SearchResults, SearchResponse, SearchResultItem } from './search';
export type { FilaItem, FilaHoje, SenhaPreview } from './fila-atendimento';
export { FilaPrioridade, FilaStatus } from './fila-atendimento';
export type {
	JanelaPlantao,
	DiaAberto,
	EscalaItem,
	MinhaMarcacao,
	PaginaPlantao,
	ConfiguracaoPlantao,
	StatusPresenca,
	EstadoPresenca,
	RegistroPresencaResultado,
	PresencaPendente,
	PlantaoPendente,
	Pendencias,
	ConfirmacaoItem,
	Confirmacao
} from './plantao';
export { CONFIRMACAO } from './plantao';
export type { ResumoEscala } from './plantao';
export type {
	Tenant,
	PlataformaAdmin,
	TenantCriacaoInput,
	TenantEdicaoInput,
	TenantCriado
} from './tenant';
export type {
	SituacaoPublicacao,
	PublicacaoListItem,
	Publicacao,
	DestinatarioPublicacao,
	AdvogadoPublicacao,
	SincronizacaoDjen,
	StatusDjen,
	BuscaProcessoDjen,
	OabMonitorada,
	OabMonitoradaInput,
	SugestaoOab,
	ItemBuscaParte,
	ResultadoBuscaParte,
	ImportacaoBuscaParte,
	RotuloExemplo,
	OrigemExemplo,
	ResumoExemplos,
	ParteVinculada
} from './djen';
export {
	SITUACAO_PUBLICACAO_LABEL,
	DJEN_PAPEIS_GESTAO,
	BUSCA_PARTE_MAX_DIAS,
	ROTULO_EXEMPLO_LABEL,
	ORIGEM_EXEMPLO_LABEL
} from './djen';
export type { Etiqueta, EtiquetaComUso, CorEtiqueta } from './etiqueta';
export {
	CORES_ETIQUETA,
	COR_ETIQUETA_CLASSE,
	ETIQUETA_PAPEIS_GEREM,
	chaveEtiqueta
} from './etiqueta';
export type {
	CampoDocumento,
	Colaborador,
	DocumentoGerado,
	DonoDocumento,
	FormularioDocumento,
	TipoDocumento,
	ValorCampo
} from './documento';
export {
	DOCUMENTO_PAPEIS_GERAM,
	DONO_DOCUMENTO_LABEL,
	apiDoDono,
	arquivosDoDono,
	lerDono
} from './documento';
