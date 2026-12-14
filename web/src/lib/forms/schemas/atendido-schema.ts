import { z } from 'zod/v4';
import { validateCNPJ, validateCPF } from '#lib/utils/cpf-validator.ts';

const baseAtendidoFormSchema = z
	.object({
		nome: z
			.string()
			.min(2, 'Nome deve ter pelo menos 2 caracteres')
			.max(80, 'Nome deve ter no máximo 80 caracteres'),

		data_nascimento: z.string().nonempty('Data de nascimento é obrigatória'),

		// CPF e CNPJ são opcionais (#176, #365); quando informados, são conferidos.
		cpf: z.string().refine((cpf) => !cpf || validateCPF(cpf), {
			message: 'CPF inválido'
		}),

		cnpj: z
			.string()
			.max(18, 'CNPJ deve ter no máximo 18 caracteres')
			.refine((cnpj) => !cnpj || validateCNPJ(cnpj), { message: 'CNPJ inválido' })
			.nullish(),

		telefone: z.string().max(18, 'Telefone deve ter no máximo 18 caracteres').nullish(),

		celular: z
			.string()
			.max(18, 'Celular deve ter no máximo 18 caracteres')
			.nonempty('Celular é obrigatório'),

		email: z
			.string()
			.trim()
			.pipe(
				z.union([z.literal(''), z.string().email('Email inválido').max(100, 'Email muito longo')])
			)
			.default(''),

		estado_civil: z.enum(['solteiro', 'casado', 'divorciado', 'separado', 'uniao', 'viuvo'], {
			error: 'Selecione o estado civil'
		}),

		logradouro: z
			.string()
			.max(100, 'Logradouro deve ter no máximo 100 caracteres')
			.nonempty('Logradouro é obrigatório'),

		numero: z.string().max(8, 'Número deve ter no máximo 8 caracteres').nullish(),

		complemento: z.string().max(100, 'Complemento deve ter no máximo 100 caracteres').nullish(),

		bairro: z.string().max(100, 'Bairro deve ter no máximo 100 caracteres').nullish(),

		cep: z.string().nonempty('CEP é obrigatório'),

		cidade: z
			.string()
			.max(100, 'Cidade deve ter no máximo 100 caracteres')
			.nonempty('Cidade é obrigatória'),

		estado: z
			.string()
			.max(50, 'Estado deve ter no máximo 50 caracteres')
			.nonempty('Estado é obrigatório'),

		como_conheceu: z.enum(
			['assist', 'integ', 'orgaos_pub', 'meios_com', 'nucleos', 'conhec', 'outros'],
			{
				error: 'Selecione como conheceu o núcleo'
			}
		),

		indicacao_orgao: z.string().max(80, 'Muito longo').nullish(),

		// Sem resposta pré-selecionada: a pessoa precisa responder (reteste do PR #512).
		procurou_outro_local: z.enum(['sim', 'nao'], {
			error: 'Selecione se procurou outro local'
		}),

		procurou_qual_local: z.string().trim().max(80, 'Muito longo').nullish(),

		obs: z.string().max(1000, 'Observações muito longas').nullish(),

		// Sem resposta pré-selecionada: a pessoa precisa responder (reteste do PR #512).
		pj_constituida: z.enum(['sim', 'nao'], {
			error: 'Selecione se a PJ está constituída'
		}),

		repres_legal: z.boolean().nullish(),

		nome_repres_legal: z.string().max(80, 'Nome muito longo').nullish(),

		cpf_repres_legal: z.string().nullish(),

		contato_repres_legal: z.string().max(18, 'Contato muito longo').nullish(),

		rg_repres_legal: z.string().max(50, 'RG muito longo').nullish(),

		nascimento_repres_legal: z.string().nullish(),

		pretende_constituir_pj: z.string().max(80, 'Muito longo').nullish()
	})
	.refine(
		(data) => {
			if (data.procurou_outro_local === 'sim') {
				return !!data.procurou_qual_local;
			}
			return true;
		},
		{
			message: 'Informe qual local procurou',
			path: ['procurou_qual_local']
		}
	)
	.superRefine((data, ctx) => {
		// Rascunhos antigos guardavam texto livre aqui; a API aceita só estas respostas.
		const pretende = data.pretende_constituir_pj;
		if (data.pj_constituida === 'nao' && pretende && !['sim', 'nao', 'talvez'].includes(pretende))
			ctx.addIssue({
				code: 'custom',
				path: ['pretende_constituir_pj'],
				message: 'Escolha Sim, Não ou Talvez'
			});
		// Os campos do representante só valem quando a tela os mostra (#365).
		if (data.pj_constituida !== 'sim') return;
		if (data.repres_legal == null)
			ctx.addIssue({
				code: 'custom',
				path: ['repres_legal'],
				message: 'Informe se o atendido é o representante'
			});
		if (data.repres_legal !== false) return;
		if (!data.nome_repres_legal?.trim())
			ctx.addIssue({
				code: 'custom',
				path: ['nome_repres_legal'],
				message: 'Nome do representante é obrigatório'
			});
		if (data.cpf_repres_legal && !validateCPF(data.cpf_repres_legal))
			ctx.addIssue({
				code: 'custom',
				path: ['cpf_repres_legal'],
				message: 'CPF do representante legal inválido'
			});
	});

export const atendidoCreateFormSchema = baseAtendidoFormSchema;
export const atendidoUpdateFormSchema = baseAtendidoFormSchema;

export const atendidoSearchSchema = z.object({
	search: z.string().optional(),
	show_inactive: z.boolean().optional().default(false),
	tipo_busca: z.string().optional()
});

export type AtendidoCreateFormSchema = typeof atendidoCreateFormSchema;
export type AtendidoCreateFormData = z.infer<typeof atendidoCreateFormSchema>;

export type AtendidoUpdateFormSchema = typeof atendidoUpdateFormSchema;
export type AtendidoUpdateFormData = z.infer<typeof atendidoUpdateFormSchema>;

export type AtendidoSearchFormSchema = typeof atendidoSearchSchema;

// Exceção restrita aos documentos e respostas legadas encontrados no ensaio. O estado
// original vem do GET; campos preservados são omitidos do payload de edição.
export function legacyEditSchema(original: Record<string, unknown>) {
	const fields = [
		'cpf',
		'cnpj',
		'procurou_outro_local',
		'pj_constituida',
		'repres_legal',
		'pretende_constituir_pj'
	] as const;
	const relaxed = z.object({
		...baseAtendidoFormSchema.shape,
		cpf: z.string(),
		cnpj: z.string().nullish(),
		procurou_outro_local: z.string(),
		pj_constituida: z.string()
	});
	return relaxed.superRefine((value, ctx) => {
		const checked = baseAtendidoFormSchema.safeParse(value);
		if (!checked.success)
			for (const issue of checked.error.issues) {
				const field = issue.path[0] as (typeof fields)[number];
				const preservado = (value[field] ?? '') === (original[field] ?? '');
				// Tornar uma pessoa em PJ exige CNPJ; a exceção vale só na condição original.
				const mesmaCondicaoPJ = value.pj_constituida === (original.pj_constituida ?? '');
				const dependePJ = field === 'cnpj' || field === 'repres_legal';
				if (fields.includes(field) && preservado && (!dependePJ || mesmaCondicaoPJ)) continue;
				ctx.addIssue({ code: 'custom', path: issue.path, message: issue.message });
			}
		// CPF é opcional no cadastro; apagar o já informado segue recusado, como na API
		// (PERMITE_APAGAR_CPF_NA_EDICAO, decisão pendente do PR #512).
		if (original.cpf && !value.cpf)
			ctx.addIssue({ code: 'custom', path: ['cpf'], message: 'CPF é obrigatório' });
	});
}
